import allure
from playwright.sync_api import expect


def login_form(shop):
    return shop.login_form()


@allure.id('TC-A-01')
@allure.title('TC-A-01: открыть, закрыть и повторно открыть форму входа')
def test_login_dialog(shop):
    with allure.step('Открыть форму входа и проверить поле и кнопку'):
        phone, send = login_form(shop)
        expect(send).to_be_visible()
    with allure.step('Закрыть форму и открыть снова'):
        shop.page.locator('button[data-modal-action="close"]:visible').last.click()
        expect(phone).to_have_count(0)
        login_form(shop)


@allure.id('TC-A-02')
@allure.title('TC-A-02: отказ при пустом номере телефона')
def test_empty_phone(shop):
    with allure.step('Оставить телефон пустым и проверить сообщение'):
        phone, send = login_form(shop)
        shop.request_code()
        expect(shop.page.get_by_text('Пожалуйста, введите номер телефона', exact=True)).to_be_visible()
        expect(phone).to_be_visible()
        expect(send).to_be_visible()


@allure.id('TC-A-03')
@allure.title('TC-A-03: отказ при неполном номере телефона')
def test_incomplete_phone(shop):
    with allure.step('Ввести 9 цифр после +7 и проверить ошибку, не отправляя SMS'):
        phone, send = login_form(shop)
        shop.enter_phone('900123456')
        shop.request_code()
        expect(shop.page.get_by_text('Пожалуйста, введите корректный номер телефона', exact=True)).to_be_visible()
        expect(phone).to_be_visible()
        expect(send).to_be_visible()
