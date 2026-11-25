import allure

from ui.base_page import BasePage


class CartPage(BasePage):
    def load(self):
        return self.open('/cart/')

    @allure.step('Очистить корзину и проверить пустое состояние')
    def clear(self):
        self.load()
        # Delete one item at a time. Never assume optimistic DOM removal means server persistence.
        count = self.page.locator('main .basket-item[data-product]').count()
        for _ in range(count):
            self.click_and_wait_response('main .basket-item[data-product]:first-child [data-delete]',
                                         '/local/ajax/a_new_cart2.php', 'Remove cart item')
            self.el('main .basket-item[data-product]', 'Remaining cart rows').count(count - 1)
            count -= 1
        self.load()
        self.assert_empty()

    def assert_empty(self):
        self.el('main .basket-item[data-product]', 'Empty cart rows').count(0)
        self.el('.cart-clear .ccart-title', 'Empty cart').has_text('корзина пустая')

    @allure.step('Проверить корзину: товар и вариант, количество, цена единицы и суммы')
    def assert_product(self, product):
        self.el('main .basket-item[data-product]', 'Cart rows').count(1)
        row = f'main .basket-item[data-product="{product.product_id}"] '
        self.el(row + '.basket-name a', 'Cart product name').equals(product.name)
        self.el(row + f'.basket-name a[href="{product.path}"]', 'Cart product identity').count(1)
        self.el(row + '.item-count', 'Cart quantity').equals(str(product.quantity))
        # Live cart renders LINE price, not unit price; compare to independent JSON price × quantity.
        self.el(row + '.price-current', 'Cart line sum').money_is(product.unit_price * product.quantity)
        self.el(row + '.bitem-characters', 'Cart specification').has_text(product.description)
        self.el('.basket-list [data-bsum] .number', 'Goods subtotal').money_is(
            product.unit_price * product.quantity)
        self.el('.basket-list [data-itogo] .number', 'Cart total').money_is(
            product.unit_price * product.quantity)
        self.ensure_no_captcha()

    @allure.step('Перейти к оформлению согласованного заказа')
    def checkout(self):
        # Even opening /order/ can refresh a server-side draft. Gate this, not just final submit.
        self.require_order_permission()
        self.wait_handler('.cart-action')
        self.el('.cart-action button', 'Start checkout').click()
        self.wait_path('**/order/**')
