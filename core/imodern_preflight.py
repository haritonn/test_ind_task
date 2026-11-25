"""Read-only CAPTCHA probe: registration is advisory under the user's clarified scope.

Search and add-to-cart are exercised by: pytest --target=live -m smoke
"""
import json

from core.browser import browser_session, new_context
from core.config import ROOT, Settings
from ui.auth_page import LoginPage


def main() -> int:
    settings = Settings.load()
    findings = {'scope': 'Reject CAPTCHA on login/search/add-to-cart only', 'pages': {}}
    with browser_session(settings) as browser:
        context = new_context(browser, settings)
        page = context.new_page()
        try:
            for name, path in [('login', '/auth/'), ('registration', '/registration/')]:
                response = page.goto(settings.base_url + path, wait_until='domcontentloaded')
                findings['pages'][name] = {
                    'http_status': response.status if response else None,
                    'captcha_script_count': page.locator(
                        'script[src*="recaptcha"],script[src*="smartcaptcha"]').count(),
                    'captcha_response_field_count': page.locator(
                        'input[name="g-recaptcha-response"],input[name="smart-token"]').count(),
                    'critical': name == 'login',
                }
            LoginPage(page).load()  # Explicit critical detector, not the registration detector.
        finally:
            context.close()
    target = ROOT / 'artifacts/imodern-preflight.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(findings, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Login preflight passed. Registration CAPTCHA is advisory, not a rejection. '
          'Run live smoke to verify search and cart. No credentials/contact forms submitted.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
