from urllib.parse import urlsplit

import allure

from core.models import require
from ui.base_page import BasePage


class LoginPage(BasePage):
    FORM = 'main form[name="form_auth"]'

    def load(self):
        self.open('/auth/')
        self.el(self.FORM, 'Login form').visible()
        self.ensure_no_captcha()
        return self

    def submit(self, email, password):
        # Raw secrets must never become decorator arguments or Allure parameters.
        with allure.step('Ввести email и пароль; отправить форму входа'):
            self.el(self.FORM + ' input[name="USER_LOGIN"]', 'Login email').fill(email)
            self.el(self.FORM + ' input[name="USER_PASSWORD"]', 'Login password').fill(password)
            self.ensure_no_captcha()
            self.el(self.FORM + ' input[type="submit"][name="Login"]', 'Login submit').click()
            self.ensure_no_captcha()

    def assert_transition(self):
        # /auth/ is the observed backurl; the actual form action is /personal/profile/.
        self.el(self.FORM, 'Guest login form').count(0)
        require(urlsplit(self.page.url).path in {'/personal/profile/', '/auth/'},
                'Unexpected successful-login destination')
        self.ensure_no_captcha()

    def assert_error(self, error_class):
        if error_class in {'identifier_empty', 'password_empty'}:
            field = 'USER_LOGIN' if error_class == 'identifier_empty' else 'USER_PASSWORD'
            self.el(self.FORM + f' input[name="{field}"]', 'Required login field').required_error()
        else:
            # Bitrix USER_LOGIN is text, not email: malformed email is rejected by the SERVER,
            # with the same credential error, not a fabricated client-side format message.
            self.el('main .login__error', 'Authentication error').has_text('Неверный логин или пароль')
        self.el(self.FORM, 'Login form after refusal').visible()
        self.ensure_no_captcha()

    def assert_not_submitted(self, requests):
        require(not requests, 'Native validation unexpectedly submitted the auth form')
