import logging
import secrets
from dataclasses import dataclass, replace
from pathlib import Path

import allure
import pytest
from playwright.sync_api import expect

from core.browser import browser_session, new_context
from core.config import ROOT, Settings, order_permission
from core.models import Account, Recipient, ShopData
from core.reporting import attach_failure, write_environment
from core.security import audit_results, configure_logging, redactor
from ui.customer_state import CustomerState


def pytest_addoption(parser):
    parser.addoption('--target', choices=['live', 'contract'], default='live',
                     help='live=imodern.ru, contract=LOCAL simulated UI; never equivalent results')
    parser.addoption('--allow-orders', action='store_true',
                     help='Permit order/contact operations; live additionally requires ORDER_CONSENT')


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    config.option.allure_no_capture = True
    if not config.option.allure_report_dir:
        config.option.allure_report_dir = str(ROOT / f'artifacts/{config.getoption("--target")}-results')


@pytest.fixture(scope='session')
def target(pytestconfig):
    return pytestconfig.getoption('--target')


@pytest.fixture(scope='session')
def settings(target):
    result = Settings.load()
    configure_logging(result.log_level, ROOT / f'artifacts/{target}.log')
    expect.set_options(timeout=result.timeout_ms)
    return result


@pytest.fixture(scope='session')
def shop_data(settings):
    return ShopData.load(settings.data_file)


@pytest.fixture(scope='session')
def contract_site(shop_data):
    from autotest.support.contract_site import serve_contract
    with serve_contract(shop_data) as site:
        yield site


@pytest.fixture(scope='session')
def runtime_settings(settings, target, request):
    if target == 'contract':
        return replace(settings, base_url=request.getfixturevalue('contract_site').url)
    return settings


@pytest.fixture(scope='session')
def account(settings, target, request):
    if target == 'contract':
        return request.getfixturevalue('contract_site').account
    try:
        return Account.load(settings.account_file)
    except AssertionError as error:
        allure.dynamic.label('precondition', 'BLOCKED')
        pytest.fail(redactor.clean(error), pytrace=False)


@pytest.fixture(scope='session')
def recipient(settings, target, request):
    if target == 'contract':
        return request.getfixturevalue('contract_site').recipient
    try:
        return Recipient.load(settings.order_file)
    except AssertionError as error:
        allure.dynamic.label('precondition', 'BLOCKED')
        pytest.fail(redactor.clean(error), pytrace=False)


@pytest.fixture(scope='session')
def browser(runtime_settings, target, pytestconfig):
    with browser_session(runtime_settings) as result:
        write_environment(Path(pytestconfig.option.allure_report_dir), runtime_settings,
                          result.version, target)
        yield result


@pytest.fixture(autouse=True)
def label_target(target):
    allure.dynamic.label('target', target)
    allure.dynamic.parent_suite('LIVE imodern.ru' if target == 'live' else 'LOCAL CONTRACT — NOT LIVE')


@pytest.fixture
def page(browser, runtime_settings, target, request, pytestconfig):
    permit = bool(request.node.get_closest_marker('e2e')) and order_permission(
        target, pytestconfig.getoption('--allow-orders'))
    context = new_context(browser, runtime_settings, permit_orders=permit)
    result = context.new_page()
    request.node._diagnostic_page = result
    logging.getLogger('automation.test').info('START %s [%s]', request.node.nodeid, target)
    try:
        yield result
    finally:
        context.close()
        logging.getLogger('automation.test').info('END %s [%s]', request.node.nodeid, target)


@dataclass(repr=False)
class AuthValues:
    email: str
    password: str
    account: Account | None

    def __repr__(self):
        return 'AuthValues([REDACTED])'


@pytest.fixture
def auth_values(case, request, settings, target):
    user = request.getfixturevalue('account') if case.identifier_source == 'U1' else None
    if user is not None:
        valid_password = user.password
    elif target == 'contract':
        valid_password = request.getfixturevalue('contract_site').account.password
    else:
        # For an empty/malformed/unknown identifier, admissible password SYNTAX suffices.
        valid_password = secrets.token_urlsafe(24)
    email = {'U1': user.email if user else '', 'empty': '', 'malformed': 'not-an-email',
             'unknown': f'absent-{secrets.token_hex(16)}@example.com'}[case.identifier_source]
    password = {'valid': valid_password, 'empty': '', 'wrong': valid_password + '!invalid'}[
        case.password_source]
    redactor.register(email, password)
    return AuthValues(email, password, user)


@pytest.fixture
def clean_auth_cart(case, page, browser, runtime_settings, request):
    if case.expected != 'success':
        yield
        return
    context = new_context(browser, runtime_settings)
    try:
        CustomerState.prepare(context, request.getfixturevalue('account'))
    finally:
        context.close()
    yield
    CustomerState.cleanup(page)


@pytest.fixture
def allow_orders(pytestconfig, target):
    if not order_permission(target, pytestconfig.getoption('--allow-orders')):
        allure.dynamic.label('precondition', 'BLOCKED')
        pytest.fail('BLOCKED: order/contact operations are disabled. Use --allow-orders; '
                    'live additionally requires the explicit ORDER_CONSENT value from README. '
                    'An unexecuted E2E is NOT a pass.', pytrace=False)


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    directory = Path(session.config.option.allure_report_dir)
    if directory.is_dir() and not audit_results(directory, session.config.getoption('--target')):
        session.exitstatus = 1
        print('PRIVACY AUDIT FAILED: private values found in Allure artifacts (values withheld).')


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if call.excinfo:
        call.excinfo.value.args = (redactor.clean(str(call.excinfo.value)),)
    if report.failed:
        report.longrepr = redactor.clean(str(report.longrepr))
        logging.getLogger('automation.test').error('FAIL %s [%s]', item.nodeid, report.when)
        if report.when in {'setup', 'call'}:
            attach_failure(getattr(item, '_diagnostic_page', None))
        allure.attach(redactor.clean(str(report.longrepr)), 'failure-safe', allure.attachment_type.TEXT)
