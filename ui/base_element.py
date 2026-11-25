import logging
import re

from playwright.sync_api import Error, expect

from core.models import money, require

log = logging.getLogger("automation.element")


class BaseElement:
    """All locators are CSS/XPath and all input values are intentionally omitted in logs."""
    def __init__(self, locator, name):
        self.locator = locator
        self.name = name

    def _run(self, action, operation):
        log.debug("%s: %s", action, self.name)
        try:
            return operation()
        except (Error, AssertionError):
            # Playwright call logs contain fill values, including passwords.
            log.error("%s failed: %s", action, self.name)
            raise AssertionError(f"UI {action} failed: {self.name} (timeout or state mismatch)") from None

    def click(self, double=False):
        self._run("double click" if double else "click",
                  self.locator.dblclick if double else self.locator.click)

    def fill(self, value):
        self._run("fill [REDACTED]", lambda: self.locator.fill(str(value)))

    def check(self):
        self._run("check", self.locator.check)

    def select(self, *, label=None, value=None):
        self._run("select", lambda: self.locator.select_option(
            **({"label": label} if label is not None else {"value": value})))

    def visible(self):
        self._run("wait visible", lambda: expect(self.locator).to_be_visible())

    def hidden(self):
        self._run("wait hidden", lambda: expect(self.locator).to_be_hidden())

    def text(self):
        return self._run("read text", self.locator.inner_text).strip()

    def value(self):
        return self._run("read value", self.locator.input_value)

    def attribute(self, name):
        return self._run("read attribute", lambda: self.locator.get_attribute(name))

    def has_text(self, text):
        self._run("wait text", lambda: expect(self.locator).to_contain_text(text))

    def equals(self, text):
        self._run("wait exact text", lambda: expect(self.locator).to_have_text(text, use_inner_text=True))

    def count(self, expected):
        self._run("wait count", lambda: expect(self.locator).to_have_count(expected))

    def money_is(self, expected):
        amount = f'{expected:.2f}'
        whole, fraction = amount.split('.')
        grouped = r'[\s\u00a0\u202f]*'.join(whole)
        decimals = r'(?:[.,]00)?' if fraction == '00' else '[.,]' + fraction
        pattern = re.compile(r'^\s*' + grouped + decimals + r'\s*(?:₽|руб\.?)?\s*$')
        self._run('wait monetary value', lambda: expect(self.locator).to_have_text(
            pattern, use_inner_text=True))
        require(money(self.text()) == expected, f'Monetary mismatch: {self.name}')

    def required_error(self):
        invalid = self._run('native required validation', lambda: self.locator.evaluate(
            '(e) => e.validity.valueMissing && e.validationMessage.length > 0'))
        require(invalid, f'Expected required-field validation: {self.name}')

    def checked(self):
        self._run('wait checked', lambda: expect(self.locator).to_be_checked())

    def has_value(self, value):
        self._run("wait input value", lambda: expect(self.locator).to_have_value(str(value)))

    def enabled(self):
        self._run("wait enabled", lambda: expect(self.locator).to_be_enabled())

    def same_private_text(self, expected):
        require(self.text() == expected, f"Private value mismatch: {self.name}")

    def normalized_private_text(self, expected):
        actual = re.sub(r'\s+', ' ', self.text()).replace(' ,', ',')
        require(actual == expected, f"Private value mismatch: {self.name}")
