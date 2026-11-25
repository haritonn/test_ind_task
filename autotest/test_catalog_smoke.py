import allure
import pytest

from ui.cart_page import CartPage
from ui.catalog_page import CatalogPage, ProductPage
from ui.customer_state import CustomerState


@allure.id('AT-M-SMOKE')
@allure.feature('Поиск и корзина без заказа')
@allure.title('AT-M-SMOKE: поиск Blanca → карточка → T1 ×2 в корзине → очистка')
@pytest.mark.smoke
def test_search_product_cart(page, shop_data):
    cart = CartPage(page)
    cart.clear()
    try:
        CatalogPage(page).search(shop_data.product)
        product = ProductPage(page)
        product.assert_product(shop_data.product)
        product.add(shop_data.product)
        cart.load()
        cart.assert_product(shop_data.product)
        with allure.step('Перезагрузить корзину: товар, вариант, количество и сумма сохранены'):
            cart.load()
            cart.assert_product(shop_data.product)
    finally:
        CustomerState.cleanup(page)
