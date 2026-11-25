import logging
from urllib.parse import urlsplit

import allure
from playwright.sync_api import Error

from core.models import require
from ui.base_element import BaseElement

log = logging.getLogger('automation.page')


class BasePage:
    def __init__(self, page):
        self.page = page

    def el(self, css, name):
        return BaseElement(self.page.locator(css), name)

    def open(self, path):
        log.info('Open page: %s', urlsplit(path).path)  # Never log URL queries (may contain tokens).
        try:
            response = self.page.goto(path, wait_until='domcontentloaded')
            require(response is not None and response.status < 400, 'HTTP page load failed')
        except Error:
            raise AssertionError('Page navigation failed (network or timeout)') from None
        return self

    def ensure_no_captcha(self):
        # Scope this to critical login/search/add-to-cart operations per the user's clarification.
        captcha = self.page.locator(
            'iframe[src*="captcha"], .g-recaptcha, .h-captcha, .smart-captcha, '
            'input[name="cf-turnstile-response"], input[name="g-recaptcha-response"], '
            'textarea[name="g-recaptcha-response"], input[name="smart-token"], '
            'script[src*="recaptcha"], script[src*="smartcaptcha"], #challenge-running'
        )
        require(captcha.count() == 0, 'CAPTCHA detected on a critical operation; do not bypass it')

    def wait_path(self, pattern):
        try:
            self.page.wait_for_url(pattern, wait_until='domcontentloaded')
        except Error:
            raise AssertionError('Expected page transition did not occur') from None

    def wait_handler(self, css):
        # The real product scripts bind onclick AFTER DOMContentLoaded. Visibility alone is insufficient.
        try:
            self.page.wait_for_function(
                '(s) => typeof document.querySelector(s)?.onclick === "function"', arg=css)
        except Error:
            raise AssertionError('UI handler initialization timed out') from None

    def click_and_wait_response(self, css, endpoint, name):
        try:
            with self.page.expect_response(lambda r: urlsplit(r.url).path == endpoint) as event:
                self.el(css, name).click()
            require(event.value.ok, f'UI server action failed: {name}')
        except Error:
            raise AssertionError(f'UI response timed out: {name}') from None

    def assert_path(self, prefix):
        require(urlsplit(self.page.url).path.startswith(prefix), 'Unexpected page path')

    @allure.step('Подтвердить сессию U1 через защищённый профиль и идентификатор')
    def assert_user(self, account):
        self.open('/personal/profile/')
        self.el('main form[name="form_auth"]', 'Guest login form').count(0)
        self.el('main', 'Private profile').visible()
        # Profile is protected; do not rely only on cookies or a generic "logged in" icon.
        body = self.el('main', 'Private profile').text()
        inputs = self.page.locator('main input').evaluate_all('es => es.map(e => e.value)')
        require(account.email.casefold() in {v.casefold() for v in inputs}
                or account.email.casefold() in body.casefold(), 'Profile does not identify U1')
        if account.name:
            require(account.name in inputs or account.name in body, 'Unexpected U1 profile name')

    @allure.step('Проверить отсутствие авторизованной сессии и закрытость профиля')
    def assert_guest(self):
        self.open('/personal/profile/')
        # The live site keeps /personal/profile/ but shows an auth form (no redirect to /login).
        self.el('main form[name="form_auth"] input[name="USER_LOGIN"]', 'Protected login').visible()
        self.el('main form[name="form_auth"] input[name="USER_PASSWORD"]', 'Protected password').visible()

    def require_order_permission(self):
        guard = getattr(self.page.context, '_request_guard', None)
        require(guard is not None and guard.permit_orders,
                'BLOCKED: contact requests and order mutations require explicit permission')
