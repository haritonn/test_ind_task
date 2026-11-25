import logging
from contextlib import contextmanager

from playwright.sync_api import Error, sync_playwright

from core.safety import RequestGuard

log = logging.getLogger("automation.browser")


@contextmanager
def browser_session(settings):
    with sync_playwright() as playwright:
        try:
            browser = getattr(playwright, settings.browser).launch(
                headless=settings.headless, executable_path=settings.executable_path,
                slow_mo=settings.slow_mo_ms,
            )
        except Error:
            raise RuntimeError("Browser launch failed; run playwright install <browser>") from None
        log.info("Browser started: %s; isolated context, no saved session", settings.browser)
        try:
            yield browser
        finally:
            browser.close()


def new_context(browser, settings, permit_orders=False):
    context = browser.new_context(base_url=settings.base_url, locale='ru-RU',
                                  viewport={'width': 1440, 'height': 1000})
    context.set_default_timeout(settings.timeout_ms)
    context.set_default_navigation_timeout(settings.navigation_timeout_ms)
    guard = RequestGuard(settings.base_url, permit_orders)
    context._request_guard = guard
    context.route('**/*', guard.route)
    return context
