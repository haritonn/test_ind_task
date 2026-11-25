import logging
import platform
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit

import allure

from core.security import redactor

log = logging.getLogger('automation.report')


def attach_failure(page):
    """Redact rendered text before screenshot; if redaction fails, do NOT take a raw shot."""
    try:
        if page is None or page.is_closed():
            raise RuntimeError('page is unavailable')
        # Hide private areas even if they contain unexpected server-side profile values.
        page.add_style_tag(content='''
            /* Structural screenshot: text stays invisible even if asynchronous DOM changes occur. */
            *, *::before, *::after { color: transparent !important; text-shadow: none !important;
                background-image: none !important; -webkit-text-fill-color: transparent !important; }
            input, textarea, select, .order-user, .order-delivery-more, .bx-profile,
            .order-details-area, .address-list, iframe,
            img, svg, canvas, video, [autocomplete], [type="hidden"] {
                visibility: hidden !important; }
        ''')
        page.evaluate('''(values) => {
            const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
            const nodes = []; while (walker.nextNode()) nodes.push(walker.currentNode);
            for (const node of nodes) {
                let text = node.textContent;
                for (const value of values) text = text.split(value).join('[REDACTED]');
                text = text.replace(/[\\w.+-]+@[\\w.-]+\\.[A-Za-z]{2,}/g, '[EMAIL]');
                text = text.replace(/\\+?\\d[\\d ()-]{8,}\\d/g, '[PHONE]');
                node.textContent = text;
            }
        }''', redactor.values())
        image = page.screenshot(full_page=True, animations='disabled',
                                mask=[page.locator('input, textarea, select, iframe')])
        allure.attach(image, 'failure-sanitized', allure.attachment_type.PNG)
    except Exception:
        reason = 'Sanitized screenshot unavailable: page closed or redaction/capture failed.'
        log.warning(reason)
        allure.attach(reason, 'screenshot-unavailable', allure.attachment_type.TEXT)


def write_environment(directory: Path, settings, browser_version, target='live'):
    directory.mkdir(parents=True, exist_ok=True)
    lines = {'Python': platform.python_version(), 'OS': platform.system(),
             'Browser': settings.browser, 'Browser.version': browser_version,
             'Playwright': version('playwright'), 'pytest': version('pytest'),
             'allure-pytest': version('allure-pytest'),
             'Target': 'LIVE imodern.ru' if target == 'live' else 'LOCAL CONTRACT (NOT LIVE)',
             'Site': urlsplit(settings.base_url).hostname,
             'Timeout.ms': settings.timeout_ms, 'Data.source': settings.data_file.name}
    (directory / 'environment.properties').write_text(
        '\n'.join(f'{key}={value}' for key, value in lines.items()), encoding='utf-8')
