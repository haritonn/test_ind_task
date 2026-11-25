"""Save or check an EXISTING dedicated imodern account. Never register a live user."""
import argparse
import getpass
import json
import os
from dataclasses import asdict

from core.browser import browser_session, new_context
from core.config import ROOT, Settings
from core.models import Account
from core.security import configure_logging
from ui.auth_page import LoginPage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify login and private profile only')
    args = parser.parse_args()
    settings = Settings.load()
    configure_logging(settings.log_level, ROOT / 'artifacts/account-check.log')
    if args.check:
        account = Account.load(settings.account_file)
        with browser_session(settings) as browser:
            context = new_context(browser, settings)
            try:
                login = LoginPage(context.new_page()).load()
                login.submit(account.email, account.password)
                login.assert_transition()
                login.assert_user(account)
            finally:
                context.close()
        print('Dedicated imodern account verified. No contact or order requests permitted.')
        return
    if settings.account_file.exists():
        print('Account file already exists; not overwritten. Use --check to verify it.')
        return
    print('Manually prepare an imodern account first. This command does NOT register anyone.')
    account = Account(getpass.getpass('Existing account email (hidden): '),
                      getpass.getpass('Password (hidden): '),
                      getpass.getpass('Profile name (optional, hidden): '))
    settings.account_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(settings.account_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump({'site': 'imodern.ru', **asdict(account)}, stream, ensure_ascii=False)
    print('Existing account saved locally with permissions 0600; credentials not printed.')


if __name__ == '__main__':
    main()
