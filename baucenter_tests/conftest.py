import logging
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import allure
import allure_commons
import pytest
from playwright.sync_api import sync_playwright

from core.baucenter_logging import BaucenterLogListener
from core.config import ROOT
from core.reporting import attach_failure
from core.security import audit_results, configure_logging, redactor
from ui.baucenter_page import BaucenterPage

LOG_FILE = ROOT / 'artifacts/baucenter.log'
log = logging.getLogger('automation.baucenter.session')


def is_baucenter(item):
    return Path(item.path).is_relative_to(ROOT / 'baucenter_tests')


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    level = os.getenv('LOG_LEVEL', 'INFO').upper()
    level = 'WARNING' if level == 'WARN' else level
    if level not in {'DEBUG', 'INFO', 'WARNING', 'ERROR'}:
        raise pytest.UsageError('LOG_LEVEL must be DEBUG, INFO, WARN/WARNING or ERROR')
    configure_logging(level, LOG_FILE, mode='w', logger_name='automation.baucenter')
    config.option.allure_no_capture = True
    if not config.option.allure_report_dir:
        config.option.allure_report_dir = str(ROOT / 'artifacts/baucenter-results')
    config._baucenter_log_listener = BaucenterLogListener()
    allure_commons.plugin_manager.register(config._baucenter_log_listener)
    log.info('RUN START utc=%s level=%s', datetime.now(timezone.utc).isoformat(), level)
    log.info('Log masking enabled: SafeFormatter / Redactor; file=%s', LOG_FILE.name)


def pytest_unconfigure(config):
    listener = getattr(config, '_baucenter_log_listener', None)
    if listener is not None:
        allure_commons.plugin_manager.unregister(listener)


def pytest_runtest_setup(item):
    if is_baucenter(item):
        item._baucenter_log_offset = LOG_FILE.stat().st_size
        item._baucenter_status = 'passed'
        log.info('TEST START %s', item.nodeid)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    if not is_baucenter(item):
        return
    report = outcome.get_result()
    if call.excinfo:
        call.excinfo.value.args = (redactor.clean(str(call.excinfo.value)),)
    if report.failed:
        item._baucenter_status = 'failed'
        report.longrepr = redactor.clean(str(report.longrepr))
        log.error('TEST FAILED phase=%s test=%s', report.when, item.nodeid)
        if report.when in {'setup', 'call'}:
            attach_failure(getattr(item, '_diagnostic_page', None))
    elif report.skipped:
        item._baucenter_status = 'skipped'
        log.warning('TEST SKIPPED phase=%s test=%s', report.when, item.nodeid)
    else:
        log.debug('PHASE PASSED phase=%s test=%s', report.when, item.nodeid)
    if report.when == 'teardown':
        log.info('TEST END %s status=%s', item.nodeid, item._baucenter_status.upper())
        with LOG_FILE.open('rb') as stream:
            stream.seek(item._baucenter_log_offset)
            text = stream.read().decode('utf-8', errors='replace')
        allure.attach(redactor.clean(text), 'execution-log', allure.attachment_type.TEXT)


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    log.info('RUN END pytest_exit=%s', exitstatus)
    directory = Path(session.config.option.allure_report_dir)
    if directory.is_dir() and not audit_results(directory, 'live-baucenter'):
        session.exitstatus = 1
        log.error('PRIVACY AUDIT FAILED (values withheld)')


@contextmanager
def open_shop(confirm_city=True, request=None):
    slow_mo = int(os.getenv('SLOW_MO_MS', '0'))
    headless = os.getenv('HEADLESS', 'true').lower() != 'false'
    with sync_playwright() as playwright:
        log.info('BROWSER START chromium headless=%s slow_mo_ms=%s; isolated context',
                 headless, slow_mo)
        browser = playwright.chromium.launch(headless=headless, slow_mo=slow_mo)
        try:
            page = browser.new_page(locale='ru-RU', viewport={'width': 1440, 'height': 1000})
            if request:
                request.node._diagnostic_page = page
            page.set_default_timeout(20_000)
            with allure.step('Открыть https://baucenter.ru в чистой сессии'):
                shop = BaucenterPage(page)
                shop.open(confirm_city=confirm_city)
            yield shop
        finally:
            browser.close()
            log.info('BROWSER CLOSED')


@pytest.fixture
def shop(request):
    with open_shop(request=request) as shop:
        yield shop


@pytest.fixture
def city_shop(request):
    with open_shop(confirm_city=False, request=request) as shop:
        yield shop
