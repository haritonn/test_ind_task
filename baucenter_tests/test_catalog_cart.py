import re
from urllib.parse import parse_qs, urlsplit

import allure
from playwright.sync_api import expect

from ui.baucenter_page import CAT_NAME, SKU


@allure.id('TC-M-02')
@allure.title('TC-M-02: переход в категорию мебели для ванной')
def test_category(shop):
    with allure.step('Перейти в категорию по ссылкам каталога, не пользуясь поиском'):
        shop.open_catalog(via_menu=True)
    with allure.step('Сверить категорию в заголовке и хлебных крошках'):
        expect(shop.main.get_by_text(CAT_NAME, exact=True)).to_have_count(2)
        expect(shop.main.get_by_role('link', name='Мебель и зеркала для ванных комнат', exact=True).first).to_be_visible()
    with allure.step('Открыть вкладку товаров и проверить первую ссылку на карточку'):
        shop.main.get_by_role('button', name='Товары', exact=True).click()
        expect(shop.price_links.first).to_have_attribute('href', re.compile(r'/product/.*-37639-\d+/'), timeout=15_000)


@allure.id('TC-M-05')
@allure.title('TC-M-05: фильтрация по обеим границам цены')
def test_price_range(shop):
    with allure.step('Ограничить цены диапазоном 14 990–22 990 ₽'):
        shop.product_listing()
        shop.set_range(14990, 22990)
        query = parse_qs(urlsplit(shop.page.url).query)
        assert any(k.endswith('_MIN') and v == ['14990'] for k, v in query.items())
        assert any(k.endswith('_MAX') and v == ['22990'] for k, v in query.items())
    with allure.step('Сверить цены и включение границ в обеих сортировках'):
        shop.sort_prices(True)
        assert shop.prices(14990, 22990, True)[0] == 14990
        shop.sort_prices(False)
        assert shop.prices(14990, 22990, False)[0] == 22990


@allure.id('TC-M-07')
@allure.title('TC-M-07: сортировка цен с сохранением синего фильтра')
def test_sorting(shop):
    shop.product_listing()
    shop.toggle_blue()
    shop.page.wait_for_url(lambda url: 'arrFilter_5323_' in url)
    with allure.step('Сначала дешёвые: цены не убывают'):
        shop.sort_prices(True)
        low_first = shop.prices(ascending=True)
        assert 'arrFilter_5323_' in shop.page.url
    with allure.step('Сначала дорогие: цены не возрастают, фильтр сохранён'):
        shop.sort_prices(False)
        high_first = shop.prices(ascending=False)
        assert 'arrFilter_5323_' in shop.page.url
        assert high_first[0] > low_first[0]


@allure.id('TC-M-08')
@allure.title('TC-M-08: согласованность данных выдачи и карточки')
def test_product_data(shop):
    with allure.step('Найти T1 по названию и считать цену выдачи'):
        shop.search('Валенсия')
        result = shop.price_links.filter(has=shop.page.locator('.currency')).and_(
            shop.main.locator(f'a[href$="-{SKU}/"]'))
        expect(result.first).to_be_visible(timeout=20_000)
        raw = result.first.inner_text()
        price = re.search(r'(\d[\d\s]*)\s*₽\s*/шт\.', raw)
        assert price
        expected_price = int(re.sub(r'\s', '', price[1]))
    with allure.step('Сравнить цену и единицу продажи, проверить характеристики и доступность'):
        shop.search(SKU)
        assert shop.product_price() == expected_price
        expect(shop.main.get_by_text('Характеристики', exact=True).first).to_be_visible()
        expect(shop.main.get_by_role('button', name='В корзину', exact=True).nth(1)).to_be_enabled()


@allure.id('TC-M-10')
@allure.title('TC-M-10: добавление товара в пустую гостевую корзину')
def test_add_to_cart(shop):
    with allure.step('Проверить пустую гостевую корзину'):
        shop.open_cart()
        expect(shop.main.get_by_text('Корзина пуста', exact=True)).to_be_visible()
    with allure.step('Добавить T1 и проверить подтверждение в карточке'):
        shop.add_product()
