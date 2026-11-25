import os
from contextlib import contextmanager

import allure
import pytest
from playwright.sync_api import sync_playwright

from ui.baucenter_page import BaucenterPage


@contextmanager
def open_shop(confirm_city=True):
    slow_mo = int(os.getenv('SLOW_MO_MS', '0'))
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=os.getenv('HEADLESS', 'true').lower() != 'false', slow_mo=slow_mo,
        )
        try:
            page = browser.new_page(locale='ru-RU', viewport={'width': 1440, 'height': 1000})
            page.set_default_timeout(20_000)
            with allure.step('Открыть https://baucenter.ru в чистой сессии'):
                shop = BaucenterPage(page)
                shop.open(confirm_city=confirm_city)
            yield shop
        finally:
            browser.close()


@pytest.fixture
def shop():
    with open_shop() as shop:
        yield shop


@pytest.fixture
def city_shop():
    with open_shop(confirm_city=False) as shop:
        yield shop
