import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
ORDER_CONSENT = 'I_AUTHORIZE_IMODERN_TEST_ORDER_AND_CONTACT_REQUESTS'


@dataclass(frozen=True)
class Settings:
    base_url: str
    browser: str
    headless: bool
    timeout_ms: int
    navigation_timeout_ms: int
    data_file: Path
    account_file: Path
    order_file: Path
    log_level: str
    executable_path: str | None
    slow_mo_ms: int = 0

    @classmethod
    def load(cls):
        load_dotenv(ROOT / '.env', override=False)
        base = os.getenv('BASE_URL', 'https://imodern.ru').rstrip('/')
        parsed = urlsplit(base)
        if (parsed.hostname not in {'imodern.ru', 'www.imodern.ru', 'localhost', '127.0.0.1'}
                or parsed.scheme not in {'http', 'https'} or parsed.username or parsed.password
                or parsed.query or parsed.fragment or parsed.path):
            raise ValueError('BASE_URL must be the imodern origin or a local test stand')
        if parsed.hostname in {'imodern.ru', 'www.imodern.ru'} and parsed.scheme != 'https':
            raise ValueError('Use HTTPS for imodern.ru')
        browser = os.getenv('BROWSER', 'chromium')
        if browser not in {'chromium', 'firefox', 'webkit'}:
            raise ValueError('BROWSER must be chromium, firefox or webkit')
        level = os.getenv('LOG_LEVEL', 'INFO').upper()
        level = 'WARNING' if level == 'WARN' else level
        if level not in {'DEBUG', 'INFO', 'WARNING', 'ERROR'}:
            raise ValueError('Invalid LOG_LEVEL')
        timeout = int(os.getenv('TIMEOUT_MS', '20000'))
        navigation = int(os.getenv('NAVIGATION_TIMEOUT_MS', '60000'))
        if timeout <= 0 or navigation <= 0:
            raise ValueError('Timeouts must be positive')
        headless = os.getenv('HEADLESS', 'true').lower()
        if headless not in {'true', 'false'}:
            raise ValueError('HEADLESS must be true or false')
        slow_mo = int(os.getenv('SLOW_MO_MS', '0'))
        if slow_mo < 0:
            raise ValueError('SLOW_MO_MS must be non-negative')
        return cls(base, browser, headless == 'true', timeout, navigation,
                   ROOT / os.getenv('DATA_FILE', 'data/shop.json'),
                   ROOT / os.getenv('ACCOUNT_FILE', '.local/imodern-account.json'),
                   ROOT / os.getenv('ORDER_FILE', '.local/imodern-order.json'), level,
                   os.getenv('BROWSER_EXECUTABLE') or None, slow_mo)


def order_permission(target: str, allow_orders: bool) -> bool:
    return (allow_orders and
            (target == 'contract' or os.getenv('ORDER_CONSENT') == ORDER_CONSENT))
