"""Screenshot diagnostics (explicitly selected module)."""
import allure
import pytest


@allure.id('DEMO-FAIL-01')
@allure.feature('Диагностика')
@allure.title('DEMO-FAIL-01: скриншот при ошибке')
def test_failure_screenshot(page):
    page.set_content('''<!doctype html><html lang="ru"><meta charset="utf-8">
        <style>
            body { margin:0; background:#edf1f7; color:#26334d; font:20px sans-serif; }
            header { background:#26334d; padding:28px 48px; color:white; }
            main { margin:48px auto; width:780px; padding:36px;
                   border-radius:16px; background:white; border:2px solid #ccd5e3; }
            .product { padding:24px; border:1px solid #ccd5e3; border-radius:8px; }
            .failure { background:#ffe1e1; color:#8c1d1d; border-left:8px solid #d32f2f;
                       padding:24px; margin:24px 0; }
            .expected { color:#45556d; font-size:18px; }
        </style>
        <header>Корзина · LOCAL</header>
        <main><h1>Ошибка добавления товара</h1>
            <div class="product"><strong>Стул Blanca, кремовый</strong>
                <p>Количество: 2 шт.</p><p>Цена: 31 725 ₽ / шт.</p></div>
            <section class="failure" role="alert">Не удалось добавить товар в корзину.</section>
            <p class="expected">Ожидалось сообщение: «Товар добавлен».</p>
        </main></html>''')
    page._readable_fixture_screenshot = True
    pytest.fail('Ожидалось: «Товар добавлен». Получено: «Не удалось добавить товар в корзину».',
                pytrace=False)
