import re
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect

BASE_URL = 'https://baucenter.ru'
SKU = '416000901'
PRODUCT = 'Пенал FLUMEN DESIGN Валенсия 35 см напольный синий'
CATEGORY = '/catalog/mebel-dlya-vannykh-komnat-ctg-29394-29418-37639/'
CAT_NAME = 'Мебель для ванных комнат'
PRICE = r'([\d\s\u00a0\u202f]+)₽/шт\.'


class BaucenterPage:
    def __init__(self, page):
        self.page = page
        self.search_field = page.locator('input[type="search"][name="search"]')
        self.main = page.locator('main')

    def open(self, confirm_city=True):
        response = self.page.goto(BASE_URL, wait_until='domcontentloaded')
        assert response and response.ok, 'Главная страница Бауцентра недоступна'
        expect(self.search_field).to_be_visible()
        confirm = self.page.get_by_role('button', name='Да', exact=True)
        if confirm_city and confirm.is_visible():
            expect(self.page.get_by_text('Ваш город Краснодар?', exact=True)).to_be_visible()
            confirm.click()

    def search(self, query):
        self.search_field.fill(query)
        self.search_field.press('Enter')
        self.page.wait_for_url(lambda url: self._matches_search(url, query))

    @staticmethod
    def _matches_search(url, query):
        parsed = urlsplit(url)
        if parsed.hostname != 'baucenter.ru':
            return False
        if parsed.path.startswith('/search/'):
            return parse_qs(parsed.query).get('query') == [query]
        return query == SKU and parsed.path.startswith('/product/') and parsed.path.endswith(f'-{SKU}/')

    def assert_product(self):
        product_url = re.compile(rf'^https://baucenter\.ru/product/[^/]+-{SKU}/(?:\?.*)?$')
        if not product_url.search(self.page.url):
            link = self.main.locator(f'a[href^="/product/"][href$="-{SKU}/"]').filter(has_text=PRODUCT)
            expect(link).to_be_visible(timeout=20_000)
            link.click()
        expect(self.page).to_have_url(product_url)
        expect(self.main.get_by_role('heading', level=1, name=PRODUCT, exact=True)).to_be_visible()
        expect(self.main.get_by_text(SKU, exact=True).first).to_be_visible()

    def assert_named_results(self, query):
        expect(self.main.get_by_role('heading', name=f'Результаты по запросу «{query}»')).to_be_visible()
        links = self.main.get_by_role('link', name=re.compile(query, re.IGNORECASE))
        expect(links.first).to_have_attribute('href', re.compile(r'/product/'))

    def select_omsk(self):
        other = self.page.get_by_role('button', name='Нет, другой', exact=True)
        if other.is_visible():
            other.click()
        else:
            self.page.locator('header button').filter(has=self.page.get_by_text('Краснодар', exact=True)).filter(visible=True).first.click()
        self.page.get_by_text('Омск', exact=True).filter(visible=True).first.click()
        self.assert_omsk()

    def assert_omsk(self):
        expect(self.page.locator('header[itemtype] button').filter(has_text='Омск').first).to_be_visible(timeout=20_000)

    def open_catalog(self, via_menu=False):
        if via_menu:
            self.main.get_by_role('link', name='Мебель и зеркала для ванных комнат', exact=True).first.click()
            self.page.wait_for_url('**/catalog/*29418/')
            self.main.get_by_role('link', name=CAT_NAME, exact=True).first.click()
            self.page.wait_for_url('**/catalog/*37639/**')
        else:
            self.page.goto(BASE_URL + CATEGORY, wait_until='domcontentloaded')
        expect(self.main.get_by_role('heading', name=CAT_NAME, level=1, exact=True)).to_be_visible()

    def product_listing(self):
        self.open_catalog()
        self.main.get_by_role('button', name='Товары', exact=True).click()
        expect(self.price_links.first).to_be_visible(timeout=20_000)

    @property
    def price_links(self):
        return self.main.locator('a[href^="/product/"]').filter(has_text=re.compile(PRICE))

    def set_range(self, low, high):
        for i, bound, value in ((1, 'MAX', high), (0, 'MIN', low)):
            field = self.main.locator('input[type=number]').nth(i)
            field.fill(str(value))
            field.press('Tab')
            self.page.wait_for_url(re.compile(rf'arrFilter_\d+_{bound}={value}(?:&|$)'), wait_until='domcontentloaded')
            self.page.reload(wait_until='domcontentloaded')
            expect(field).to_have_value(str(value), timeout=15_000)
            # The sort control becomes available once the filtered list has settled.
            expect(self.main.locator('.baucenter-select__control').first).not_to_have_attribute('aria-disabled', 'true', timeout=15_000)

    def toggle_blue(self):
        label = self.main.locator('label').filter(has=self.page.get_by_text('Синий', exact=True))
        label.click()

    def sort_prices(self, ascending):
        self.main.locator('.baucenter-select__control').first.click()
        self.main.get_by_role('option', name='Сначала дешевле' if ascending else 'Сначала дороже').click()
        self.page.wait_for_url(re.compile('sortBy=price-' + ('asc' if ascending else 'desc')), wait_until='domcontentloaded')
        self.page.reload(wait_until='domcontentloaded')

    def prices(self, low=None, high=None, ascending=None):
        return self.page.wait_for_function('''({low, high, ascending}) => {
          const links = [...document.querySelectorAll('main a[href^="/product/"]')];
          const prices = links.map(a => a.textContent.match(/([\\d\\s]+)₽\\/шт\\./)?.[1])
            .filter(Boolean).map(s => Number(s.replace(/\\s/g, ''))).filter(Number.isFinite);
          if (!prices.length || (ascending !== null && new Set(prices).size < 2)) return false;
          if (!prices.every((p, i) => (low === null || p >= low) && (high === null || p <= high) &&
            (i === 0 || ascending === null || (ascending ? prices[i - 1] <= p : prices[i - 1] >= p)))) return false;
          return prices;
        }''', arg={'low': low, 'high': high, 'ascending': ascending}, timeout=18_000).json_value()

    def product_price(self):
        self.assert_product()
        price = self.main.locator('[class~="currency"]').filter(has_text='₽').filter(visible=True).first
        expect(price).to_be_visible(timeout=15_000)
        box = price.locator('xpath=../..')
        raw = box.inner_text()
        value = re.search(r'\d[\d\s]*', raw)
        assert value and 'шт.' in raw, 'Цена товара не указана за штуку'
        return int(re.sub(r'\s', '', value[0]))

    def open_cart(self):
        self.page.locator('header a[href="/personal/cart/"]').filter(visible=True).first.click()
        self.page.wait_for_url('**/personal/cart/**')
        expect(self.main.get_by_role('heading', name='Корзина', level=1)).to_be_visible()

    def add_product(self):
        self.search(SKU)
        self.assert_product()
        buy = self.main.get_by_role('button', name='В корзину', exact=True).nth(1)
        with self.page.expect_response(lambda r: r.url.endswith('/api/v2/basket') and r.request.method == 'PATCH') as response:
            buy.click()
        assert response.value.ok, 'Сайт отклонил добавление в гостевую корзину'
        expect(self.page.get_by_text('В корзине', exact=True).first).to_be_visible()

    def assert_in_cart(self):
        line = self.main.get_by_text(PRODUCT, exact=False).first
        expect(line, 'После добавления товар должен быть виден в гостевой корзине').to_be_visible(timeout=12_000)

    def delete_last_product(self):
        delete = self.main.get_by_role('button', name=re.compile('Удалить', re.I)).or_(
            self.main.locator('button[title*="Удалить"], button:has(svg use[href*="trash"])'))
        delete.first.click()
        confirm = self.page.get_by_role('dialog').get_by_role('button', name='Удалить', exact=True)
        if confirm.is_visible():
            confirm.click()

    def assert_no_results(self):
        expect(self.main.get_by_text('Ничего не найдено', exact=True)).to_be_visible()
        expect(self.main.get_by_text('0 товаров', exact=True)).to_be_visible()
        expect(self.main.locator('a[href*="/product/"]')).to_have_count(0)
