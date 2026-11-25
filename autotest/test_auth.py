from dataclasses import dataclass

import allure
import pytest

from ui.auth_page import LoginPage
from ui.cart_page import CartPage
from ui.catalog_page import ProductPage


@dataclass(frozen=True)
class AuthCase:
    case_id: str
    identifier_type: str
    identifier_source: str
    password_source: str
    expected: str


# Six independently reported datasets, not six functions × hidden parameter iterations.
CASES = [
    AuthCase('AT-A-01', 'email', 'U1', 'valid', 'success'),
    AuthCase('AT-A-02', 'email', 'empty', 'valid', 'identifier_empty'),
    AuthCase('AT-A-03', 'email', 'U1', 'empty', 'password_empty'),
    AuthCase('AT-A-04', 'email', 'malformed', 'valid', 'identifier_format'),
    AuthCase('AT-A-05', 'email', 'unknown', 'valid', 'account_missing'),
    AuthCase('AT-A-06', 'email', 'U1', 'wrong', 'password_wrong'),
]


@allure.epic('Автоматизация индивидуального задания')
@allure.feature('Авторизация email + пароль')
@pytest.mark.auth
@pytest.mark.parametrize('case', CASES, ids=lambda c: f'{c.case_id}-{c.expected}')
def test_login(page, case, auth_values, shop_data, clean_auth_cart):
    allure.dynamic.title(f'{case.case_id}: email / {case.expected}')
    allure.dynamic.id(case.case_id)
    allure.dynamic.story(case.expected)
    allure.dynamic.parameter('identifier', case.identifier_source)
    allure.dynamic.parameter('password', case.password_source)
    login = LoginPage(page)
    if case.expected == 'success':
        with allure.step('TC-A-05: подготовить гостевую корзину T1 ×2 перед входом'):
            CartPage(page).clear()
            product = ProductPage(page).open(shop_data.product.path)
            product.add(shop_data.product)
    login.load()
    submitted = []
    page.on('request', lambda req: submitted.append(True) if req.method == 'POST'
            and '/personal/profile/' in req.url else None)
    login.submit(auth_values.email, auth_values.password)
    if case.expected == 'success':
        login.assert_transition()
        login.assert_user(auth_values.account)
        CartPage(page).load().assert_product(shop_data.product)
    else:
        with allure.step('Проверить ожидаемую ошибку, отказ во входе и закрытость профиля'):
            login.assert_error(case.expected)
            if case.expected in {'identifier_empty', 'password_empty'}:
                login.assert_not_submitted(submitted)
            login.assert_guest()
