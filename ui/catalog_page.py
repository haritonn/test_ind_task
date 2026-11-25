import allure

from core.models import money, require
from ui.base_page import BasePage


class CatalogPage(BasePage):
    @allure.step('Найти товар по названию и проверить соответствие результатов запросу')
    def search(self, product):
        self.open('/')
        self.ensure_no_captcha()
        self.el('form.header-search input[name="q"]', 'Search query').fill(product.search)
        self.el('form.header-search button[type="submit"]', 'Search submit').click()
        self.wait_path('**/search/**')
        self.ensure_no_captcha()
        target = f'main .catalog-item:has(.catalog-item__name a[href="{product.path}"])'
        self.el(target, 'Expected search result').count(1)
        names = self.page.locator('main .catalog-item__name a').all_text_contents()
        require(bool(names) and all(product.search.casefold() in name.casefold() for name in names),
                'Search returned unrelated products')
        self.el(target + ' .catalog-item__name a', 'Search product name').equals(product.name)
        require(money(self.el(target + ' meta[itemprop="price"]', 'Search price').attribute('content'))
                == product.unit_price, 'Unexpected search product price')
        self.el(target + ' .catalog-item__name a', 'Open searched product').click()
        self.wait_path('**' + product.path)


class ProductPage(BasePage):
    @allure.step('Сверить карточку: код, название, вариант, цена, характеристики и наличие')
    def assert_product(self, product):
        self.assert_path(product.path)
        self.ensure_no_captcha()
        self.el('main h1', 'Product title').equals(product.name.upper())
        self.el('.js-sticky-prices .catalog-element__title [itemprop="name"]', 'Product name').equals(product.name)
        require(product.variant.casefold() in product.name.casefold(), 'Wrong configured variant')
        self.el('main', 'Product code').has_text('Уникальный код товара: ' + product.product_id)
        self.el('.js-sticky-prices .catalog-element__stock', 'Stock').has_text('На нашем складе')
        self.el('.js-sticky-prices .product__cost', 'Product unit price').money_is(product.unit_price)
        require(self.el('.js-sticky-prices meta[itemprop="priceCurrency"]', 'Currency').attribute(
            'content') == 'RUB', 'Unexpected currency')
        self.el('main', 'Product characteristics').has_text(product.description)
        self.el(f'.addToCart[data-id="{product.product_id}"]', 'Add to cart').visible()

    @allure.step('Выбрать количество и добавить товар в корзину без CAPTCHA')
    def add(self, product):
        self.ensure_no_captcha()
        plus = '.js-sticky-prices .product-collection__amount-inc'
        self.wait_handler(plus)
        quantity = self.el('.js-sticky-prices .product-collection__amount', 'Product quantity')
        quantity.equals('1')
        for value in range(2, product.quantity + 1):
            self.el(plus, 'Increase product quantity').click()
            quantity.equals(str(value))
        button = f'.addToCart[data-id="{product.product_id}"]'
        self.wait_handler(button)
        self.el(button, 'Add to cart').click()
        self.el('.itemAdd', 'Cart notification').has_text('Товар добавлен')
        self.ensure_no_captcha()
