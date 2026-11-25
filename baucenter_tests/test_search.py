import allure

from ui.baucenter_page import SKU


@allure.feature('LIVE baucenter.ru — Поиск')
@allure.id('TC-M-03')
@allure.title('TC-M-03: поиск по артикулу и названию')
def test_product_search(shop):
    with allure.step('Найти товар по артикулу и сверить карточку'):
        shop.search(SKU)
        shop.assert_product()
    with allure.step('Найти товар по названию и сверить карточку из выдачи'):
        shop.search('Валенсия')
        shop.assert_named_results('Валенсия')
        shop.assert_product()


@allure.feature('LIVE baucenter.ru — Поиск')
@allure.id('TC-M-04')
@allure.title('TC-M-04: запрос без совпадений и восстановление поиска')
def test_search_recovery(shop):
    with allure.step('Проверить сообщение «Ничего не найдено» и отсутствие карточек'):
        shop.search('qa_no_match_847291')
        shop.assert_no_results()
    with allure.step('Заменить запрос на артикул и проверить целевой товар'):
        shop.search(SKU)
        shop.assert_product()
