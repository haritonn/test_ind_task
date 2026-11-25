import re
from urllib.parse import parse_qs, urlsplit

import allure

from core.models import require
from ui.base_page import BasePage
from ui.checkout_page import CheckoutPage


class OrdersPage(BasePage):
    def load(self):
        return self.open('/personal/orders/')

    def numbers(self):
        self.el('main form[name="form_auth"]', 'Unauthenticated order history').count(0)
        self.el('main', 'Order history').visible()
        numbers = set()
        # Bitrix history template variants: ID links or printed order numbers.
        for href in self.page.locator('main a[href*="ID="]').evaluate_all(
                'es => es.map(e => e.getAttribute("href"))'):
            query = parse_qs(urlsplit(href).query)
            for key in ('ID', 'ORDER_ID'):
                numbers.update(v for v in query.get(key, []) if v.isdigit())
        text = self.el('main', 'Order history text').text()
        numbers.update(re.findall(r'Заказ\s*(?:№|#)?\s*(\d+)', text, re.IGNORECASE))
        return numbers

    @allure.step('Проверить ровно один новый заказ в пользовательской истории')
    def assert_one_new(self, before, number):
        self.load()
        after = self.numbers()
        require(after - before == {number} and before <= after,
                'History does not show exactly one new order; verify pagination/template')


class OrderDetailsPage(CheckoutPage):
    def load(self, number):
        require(number.isdigit(), 'Invalid order number')
        return self.open('/order/?ORDER_ID=' + number)

    @allure.step('Повторно открыть созданный заказ: тот же номер, состав, контакты и сумма')
    def assert_order(self, number, recipient, data):
        require(parse_qs(urlsplit(self.page.url).query).get('ORDER_ID') == [number],
                'Wrong saved-order URL')
        self.el(f'.order-page[data-o="{number}"]', 'Persisted order identity').visible()
        self.assert_review(recipient, data)
