import logging
import sys

import allure

from ui.auth_page import LoginPage
from ui.cart_page import CartPage


class CustomerState:
    @staticmethod
    @allure.step('Предусловие: очистить серверную корзину U1 в отдельной изолированной сессии')
    def prepare(context, account):
        page = context.new_page()
        try:
            login = LoginPage(page).load()
            login.submit(account.email, account.password)
            login.assert_transition()
            login.assert_user(account)
            CartPage(page).clear()
        finally:
            page.close()

    @staticmethod
    def cleanup(page):
        primary_failure = sys.exc_info()[0] is not None
        cleanup = page.context.new_page()
        try:
            CartPage(cleanup).clear()
        except Exception:
            if not primary_failure:
                raise
            logging.getLogger('automation.cleanup').error('Cleanup also failed; primary error preserved')
            allure.attach('Cart cleanup also failed. Primary scenario error preserved.',
                          'cleanup-failure', allure.attachment_type.TEXT)
        finally:
            cleanup.close()
