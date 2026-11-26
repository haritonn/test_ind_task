"""Offline infrastructure checks; none of these authenticates against the live shop."""
import json
import logging
from unittest.mock import Mock

import allure
import pytest
from playwright.sync_api import Error

from core.config import ORDER_CONSENT, ROOT, Settings, order_permission
from core.models import Account, Recipient, ShopData, money
from core.reporting import attach_failure
from core.safety import RequestGuard
from core.security import Redactor, SafeFormatter, configure_logging, redactor
from ui.base_element import BaseElement

pytestmark = pytest.mark.unit


@pytest.fixture
def isolated_env(monkeypatch):
    monkeypatch.setattr('core.config.load_dotenv', lambda *a, **k: None)
    for key in ('BASE_URL', 'BROWSER', 'HEADLESS', 'TIMEOUT_MS', 'NAVIGATION_TIMEOUT_MS',
                'LOG_LEVEL', 'DATA_FILE', 'ACCOUNT_FILE', 'ORDER_FILE', 'BROWSER_EXECUTABLE',
                'SHOP_EMAIL', 'SHOP_PASSWORD', 'SHOP_NAME', 'ORDER_CONSENT'):
        monkeypatch.delenv(key, raising=False)
    return monkeypatch


@pytest.mark.parametrize('level', ['DEBUG', 'INFO', 'WARN', 'WARNING', 'ERROR'])
def test_logging_levels(isolated_env, level):
    isolated_env.setenv('LOG_LEVEL', level)
    assert Settings.load().log_level == ('WARNING' if level == 'WARN' else level)


def test_default_target_does_not_read_old_demo_account(isolated_env):
    settings = Settings.load()
    assert settings.base_url == 'https://imodern.ru'
    assert settings.account_file == ROOT / '.local/imodern-account.json'


@pytest.mark.parametrize('key,value', [
    ('BASE_URL', 'https://baucenter.ru'), ('BASE_URL', 'https://demowebshop.tricentis.com'),
    ('BASE_URL', 'https://imodern.ru.evil.test'), ('BASE_URL', 'https://user:secret@imodern.ru'),
    ('BASE_URL', 'http://imodern.ru'), ('BASE_URL', 'https://imodern.ru/?secret=x'),
    ('BROWSER', 'unknown'), ('TIMEOUT_MS', '0'), ('HEADLESS', 'maybe'),
])
def test_invalid_config_rejected(isolated_env, key, value):
    isolated_env.setenv(key, value)
    with pytest.raises(ValueError):
        Settings.load()


@pytest.mark.parametrize('text,expected', [('31 725 ₽', '31725.00'),
                                         ('63\u00a0450 руб.', '63450.00'),
                                         ('1\u202f234,50 ₽', '1234.50'),
                                         ('31725.00 руб.', '31725.00'), ('0', '0.00')])
def test_money_parser(text, expected):
    assert str(money(text)) == expected


@pytest.mark.parametrize('text', ['unknown', '-1', 'Infinity'])
def test_money_parser_rejects_invalid(text):
    with pytest.raises(AssertionError):
        money(text)


def test_order_arithmetic():
    data = ShopData.load(ROOT / 'data/shop.json')
    assert str(data.subtotal) == '63450.00'
    assert str(data.total) == '63450.00'


@pytest.mark.parametrize('quantity', [0, -1, 11, 1.5, True])
def test_invalid_product_quantity_rejected(quantity):
    data = ShopData.load(ROOT / 'data/shop.json')
    from dataclasses import replace
    with pytest.raises(AssertionError):
        replace(data.product, quantity=quantity)


def test_old_account_file_is_rejected(tmp_path, isolated_env):
    path = tmp_path / 'old-account.json'
    path.write_text(json.dumps({'email': 'demo@example.com', 'password': 'legacy'}))
    with pytest.raises(AssertionError, match='another site'):
        Account.load(path)


def test_account_repr_and_load_are_private(tmp_path, isolated_env):
    path = tmp_path / 'imodern.json'
    path.write_text(json.dumps({'site': 'imodern.ru', 'email': 'test@contract.example',
                                'password': 'private-account-sentinel', 'name': 'Private Name'}))
    account = Account.load(path)
    assert account.password not in repr(account)
    assert account.email not in repr(account)
    assert '[REDACTED]' in repr(account)


def test_missing_account_is_not_a_pass(tmp_path, isolated_env):
    with pytest.raises(AssertionError, match='BLOCKED'):
        Account.load(tmp_path / 'missing.json')


def test_recipient_requires_agreed_real_format():
    with pytest.raises(AssertionError, match='phone'):
        Recipient('Test', 'not-a-phone', 'a@contract.example')


def test_orders_require_two_live_permissions(isolated_env):
    assert not order_permission('live', False)
    assert not order_permission('live', True)
    isolated_env.setenv('ORDER_CONSENT', ORDER_CONSENT)
    assert not order_permission('live', False)
    assert order_permission('live', True)
    assert order_permission('contract', True)
    assert not order_permission('contract', False)


@pytest.mark.parametrize('url,method,payload,expected', [
    ('https://imodern.ru/auth/', 'GET', '', True),
    ('https://imodern.ru/personal/profile/', 'POST', 'AUTH_FORM=Y&TYPE=AUTH&USER_PASSWORD=x', True),
    ('https://imodern.ru/personal/profile/', 'POST', 'save=Y', False),
    ('https://imodern.ru/local/ajax/a_new_cart2.php', 'POST', 'op=add', True),
    ('https://imodern.ru/local/ajax/order3.php?action=refreshOrderAjax', 'POST', '', False),
    ('https://imodern.ru/local/ajax/order3.php?action=saveOrderAjax', 'GET', '', False),
    ('https://imodern.ru/local/ajax/oneclickorder2.php', 'POST', '', False),
    ('https://imodern.ru/registration/', 'POST', '', False),
    ('https://imodern.ru/unknown-write', 'POST', '', False),
    ('https://analytics.example/log', 'POST', '', False),
])
def test_safe_request_allowlist(url, method, payload, expected):
    assert RequestGuard('https://imodern.ru').allowed(url, method, payload) is expected


def test_order_permission_never_allows_external_bank_navigation():
    guard = RequestGuard('https://imodern.ru', permit_orders=True)
    assert guard.allowed('https://imodern.ru/local/ajax/order3.php', 'POST')
    assert not guard.allowed('https://bank.example/pay', 'GET', navigation=True)
    # Third-party CAPTCHA iframes must remain detectable, not be hidden by blocking navigation.
    assert guard.allowed('https://captcha.example/iframe', 'GET', navigation=False)


def test_secret_and_contact_redaction():
    r = Redactor()
    r.register('sentinel-private-secret', '1 Private Street')
    text = r.clean('sentinel-private-secret a@example.com +1 (202) 555-0199 '
                   '1 Private Street token=private-token cookie=private-cookie '
                   '2026-11-26 16:58:10,073 2026-11-26T12:58:10.073772+00:00')
    for forbidden in ('sentinel-private-secret', 'a@example.com', '555-0199',
                      '1 Private Street', 'private-token', 'private-cookie'):
        assert forbidden not in text
    assert '2026-11-26 16:58:10,073' in text
    assert '2026-11-26T12:58:10.073772+00:00' in text


def test_log_formatter_redacts(tmp_path):
    redactor.register('private-log-sentinel')
    record = logging.LogRecord('test', logging.ERROR, '', 0, 'Value=%s',
                               ('private-log-sentinel',), None)
    assert 'private-log-sentinel' not in SafeFormatter('%(message)s').format(record)

    path = tmp_path / 'execution.log'
    name = 'automation.masking-check'
    configure_logging('DEBUG', path, mode='w', logger_name=name)
    logger = logging.getLogger(name)
    try:
        logger.info('INPUT phone=%s', 'private-log-sentinel')
        logger.info('email=%s token=%s cookie=%s', 'tester@example.com', 'sample-token', 'sample-cookie')
        logger.debug('LOCATOR CSS=input[name="phone"]')
        text = path.read_text(encoding='utf-8')
        assert 'phone=[REDACTED]' in text
        assert 'email=[EMAIL] token=[REDACTED] cookie=[REDACTED]' in text
        assert 'LOCATOR CSS=input[name="phone"]' in text
        assert text[0].isdigit() and not text.startswith('[PHONE]')
        assert all(value not in text for value in (
            'private-log-sentinel', 'tester@example.com', 'sample-token', 'sample-cookie'))
        configure_logging('INFO', path, mode='w', logger_name=name)
        logger.info('RUN START')
        assert 'INPUT' not in path.read_text(encoding='utf-8')
    finally:
        for handler in logger.handlers:
            handler.close()
        logger.handlers.clear()


def test_element_error_never_exports_playwright_fill_value():
    locator = Mock()
    locator.fill.side_effect = Error('Call log: fill("secret-input-sentinel")')
    with pytest.raises(AssertionError) as error:
        BaseElement(locator, 'Password input').fill('secret-input-sentinel')
    assert 'secret-input-sentinel' not in str(error.value)
    assert 'Password input' in str(error.value)


def test_screenshot_failure_is_fail_closed(monkeypatch):
    attachments = []
    monkeypatch.setattr('core.reporting.allure.attach', lambda *args: attachments.append(args))
    page = Mock()
    page.is_closed.return_value = False
    page.add_style_tag.side_effect = Error('could not redact')
    attach_failure(page)
    page.screenshot.assert_not_called()
    assert attachments[0][1] == 'screenshot-unavailable'


def test_sanitized_screenshot_on_local_page(page, monkeypatch):
    attachments = []
    original_attach = allure.attach
    monkeypatch.setattr('core.reporting.allure.attach', lambda *args: attachments.append(args))
    redactor.register('screenshot-private-sentinel')
    page.set_content('<h1>Diagnostic</h1><p>screenshot-private-sentinel</p>'
                     '<input value="screenshot-private-sentinel">')
    attach_failure(page)
    assert attachments[0][1] == 'failure-sanitized'
    assert attachments[0][0].startswith(b'\x89PNG')
    assert 'screenshot-private-sentinel' not in page.locator('p').inner_text()
    assert page.locator('input').evaluate('(e)=>getComputedStyle(e).visibility') == 'hidden'
    assert page.locator('h1').evaluate('(e)=>getComputedStyle(e).color') == 'rgba(0, 0, 0, 0)'
    original_attach(attachments[0][0], 'privacy-screenshot-example', allure.attachment_type.PNG)

    page.set_content('<h1>Diagnostic</h1><p>screenshot-private-sentinel</p>'
                     '<input value="screenshot-private-sentinel">')
    page._readable_fixture_screenshot = True
    attach_failure(page)
    assert attachments[1][1] == 'failure-sanitized'
    assert page.locator('h1').inner_text() == 'Diagnostic'
    assert page.locator('h1').evaluate('(e)=>getComputedStyle(e).color') != 'rgba(0, 0, 0, 0)'
    assert 'screenshot-private-sentinel' not in page.locator('p').inner_text()
    assert page.locator('input').evaluate('(e)=>getComputedStyle(e).visibility') == 'hidden'
    original_attach(attachments[1][0], 'readable-private-fixture', allure.attachment_type.PNG)


def test_auth_dataset_limit_and_classes():
    from autotest.test_auth import CASES
    assert len(CASES) == 6 <= 10
    assert len({c.case_id for c in CASES}) == len(CASES)
    assert {c.expected for c in CASES} == {
        'success', 'identifier_empty', 'password_empty', 'identifier_format',
        'account_missing', 'password_wrong',
    }


def test_critical_captcha_detector_and_noncritical_exception(page):
    from ui.base_page import BasePage
    page.set_content('<input type="hidden" name="g-recaptcha-response">')
    # Loading a noncritical page itself is allowed; detector is called explicitly at critical steps.
    with pytest.raises(AssertionError, match='CAPTCHA'):
        BasePage(page).ensure_no_captcha()
