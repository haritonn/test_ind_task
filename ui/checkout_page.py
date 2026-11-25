from urllib.parse import urlsplit

import allure

from core.models import require
from ui.base_page import BasePage


class CheckoutPage(BasePage):
    @allure.step('Заполнить согласованные контакты и принять условия продолжением оформления')
    def enter_recipient(self, recipient):
        self.require_order_permission()
        self.assert_path('/order/')
        self.el('#ORDER_PROP_1', 'Recipient name').fill(recipient.name)
        self.el('#ORDER_PROP_2', 'Recipient phone').fill(recipient.phone)
        self.el('#ORDER_PROP_3', 'Recipient email').fill(recipient.email)
        self.el('#ORDER_DESCRIPTION', 'Order comment').fill(recipient.comment)
        if self.page.locator('.order-next').is_visible():
            self.wait_handler('.order-next')
            self.el('.order-privacy', 'Implicit consent notice').has_text('оферты')
            self.el('.order-privacy', 'Implicit personal data consent').has_text('обработку данных')
            # This is NOT read-only: real JS sends a lead to oneclickorder2.php.
            self.el('.order-next .butn', 'Agree and continue checkout').click()
        self.el('.order-step-2', 'Delivery/payment step').visible()

    @allure.step('Выбрать самовывоз со склада и не использовать онлайн-оплату')
    def choose_fulfilment(self, data):
        self.require_order_permission()
        self.el(f'label[for="delivery-{data.delivery_id}"]', 'Warehouse pickup').has_text(data.shipping)
        self.el(f'label[for="delivery-{data.delivery_id}"]', 'Select pickup').click()
        self.el(f'#delivery-{data.delivery_id}', 'Selected pickup').checked()
        self.el(f'label[for="pay-{data.payment_id}"]', 'Cash payment option').visible()
        payment_text = self.el(f'label[for="pay-{data.payment_id}"]', 'Payment label').text()
        require(data.payment.casefold() in payment_text.casefold(), 'Unexpected payment method label')
        self.el(f'label[for="pay-{data.payment_id}"]', 'Select offline payment').click()
        self.el(f'#pay-{data.payment_id}', 'Selected offline payment').checked()
        self.el('.order-action .order_pay', 'Final confirmation action').equals('Оформить заказ')

    @allure.step('Сверить состав и итог, контакты, получение и оплату перед подтверждением')
    def assert_review(self, recipient, data):
        self.el('.order-page .basket-item[data-product]', 'Review cart rows').count(1)
        row = f'.order-page .basket-item[data-product="{data.product.product_id}"] '
        self.el(row + '.basket-name a', 'Review product name').equals(data.product.name)
        self.el(row + f'.basket-name a[href="{data.product.path}"]', 'Review variant identity').count(1)
        self.el(row + '.item-count', 'Review quantity').equals(str(data.product.quantity))
        self.el(row + '.price-current', 'Review line sum').money_is(data.subtotal)
        self.el('.basket-list [data-bsum] .number', 'Review goods subtotal').money_is(data.subtotal)
        if self.page.locator('.basket-list [data-delivery]').count():
            self.el('.basket-list [data-delivery] .number', 'Delivery cost').money_is(data.shipping_cost)
        else:
            require(data.shipping_cost == 0, 'Expected delivery cost is not shown')
        self.el('.basket-list [data-bitogo] .number', 'Review grand total').money_is(data.total)
        self.el('#ORDER_PROP_1', 'Review recipient name').has_value(recipient.name)
        phone = self.el('#ORDER_PROP_2', 'Review phone').value()
        require(''.join(c for c in phone if c.isdigit()) == recipient.phone.lstrip('+'),
                'Recipient phone mismatch')
        self.el('#ORDER_PROP_3', 'Review recipient email').has_value(recipient.email)
        self.el(f'#delivery-{data.delivery_id}', 'Review delivery choice').checked()
        self.el(f'#pay-{data.payment_id}', 'Review payment choice').checked()
        bonus = self.page.locator('input[name="BONUS_CNT"]')
        require(not bonus.count() or not bonus.first.is_checked(), 'Unexpected bonus usage')

    @allure.step('Подтвердить создание заказа и получить номер из сообщения об успехе')
    def confirm(self):
        self.require_order_permission()
        action = self.el('.order-action .order_pay', 'Create agreed order')
        action.equals('Оформить заказ')
        href = action.attribute('href') or ''
        destination = urlsplit(href)
        require(not destination.netloc or destination.netloc == urlsplit(self.page.url).netloc,
                'External payment URL is not permitted')
        # Never double-submit a working-shop order. Reload persistence is checked separately.
        action.click()
        self.el('.popup_carttitle', 'Order creation acknowledgement').has_text('cформирован')
        number = self.el('.popup_cart[data-id]', 'Created order number').attribute('data-id') or ''
        require(number.isdigit(), 'Missing numeric order number')
        self.el('.popup_cartnum', 'Order created status').has_text('Заказ создан')
        return number
