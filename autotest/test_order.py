import allure
import pytest

from ui.auth_page import LoginPage
from ui.cart_page import CartPage
from ui.catalog_page import CatalogPage, ProductPage
from ui.checkout_page import CheckoutPage
from ui.customer_state import CustomerState
from ui.order_page import OrderDetailsPage, OrdersPage


@allure.epic('Автоматизация индивидуального задания')
@allure.feature('Критический путь покупки')
@allure.id('AT-M-20')
@allure.title('AT-M-20: вход → поиск → карточка → корзина → создание и сохранность заказа')
@pytest.mark.e2e
def test_purchase(allow_orders, page, account, recipient, shop_data):
    login = LoginPage(page).load()
    login.submit(account.email, account.password)
    login.assert_transition()
    login.assert_user(account)
    cart = CartPage(page)
    cart.clear()
    orders = OrdersPage(page).load()
    before = orders.numbers()
    try:
        CatalogPage(page).search(shop_data.product)
        product = ProductPage(page)
        product.assert_product(shop_data.product)
        product.add(shop_data.product)
        cart.load()
        cart.assert_product(shop_data.product)
        cart.checkout()
        checkout = CheckoutPage(page)
        checkout.enter_recipient(recipient)
        checkout.choose_fulfilment(shop_data)
        checkout.assert_review(recipient, shop_data)
        number = checkout.confirm()
        details = OrderDetailsPage(page).load(number)
        details.assert_order(number, recipient, shop_data)
        with allure.step('Обновить результат: тот же номер, состав и сумма без нового заказа'):
            details.load(number)
            details.assert_order(number, recipient, shop_data)
        orders.assert_one_new(before, number)
    finally:
        # Orders are NOT deleted: the public shop exposes no administrative cleanup API.
        CustomerState.cleanup(page)
