"""Verify evidence without confusing a LOCAL contract run with live acceptance."""
import argparse
import hashlib
import json
import os

from core.config import ROOT
from core.models import require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', choices=['contract', 'live'], default='contract')
    parser.add_argument('--scope', choices=['full', 'smoke'], default='full')
    args = parser.parse_args()
    directory = ROOT / f'artifacts/{args.target}-results'
    results = [json.loads(p.read_text()) for p in directory.glob('*-result.json')]
    require(bool(results), 'Allure results are missing')
    require(all(r['status'] == 'passed' for r in results), 'Some checks were failed/blocked/unexecuted')
    require(all(any(label['name'] == 'target' and label['value'] == args.target for label in r['labels'])
                for r in results), 'Evidence mixes different targets')
    auth = [r for r in results if r.get('fullName', '').startswith('autotest.test_auth#')]
    orders = [r for r in results if r.get('fullName', '').startswith('autotest.test_order#')]
    smoke = [r for r in results if r.get('fullName', '').startswith('autotest.test_catalog_smoke#')]
    if args.scope == 'full':
        require(len(auth) == 6 and len({r['historyId'] for r in auth}) == 6,
                'Expected six independent authorization datasets')
        require(len(orders) == 1 and len(smoke) == 1, 'Full run must include E2E and cart smoke')
    else:
        require(len(smoke) == 1 and not orders and not auth, 'Expected a separate smoke-only run')
    audit = json.loads((directory / 'security-scan.json').read_text())
    require(audit['status'] == 'clean' and audit['target'] == args.target, 'Privacy audit did not pass')
    current = {p.name for p in directory.iterdir() if p.is_file() and p.name != 'security-scan.json'}
    require(current == set(audit['files_sha256']), 'Privacy audit does not cover the current artifacts')
    for filename, digest in audit['files_sha256'].items():
        require(hashlib.sha256((directory / filename).read_bytes()).hexdigest() == digest,
                'An artifact changed after the privacy audit')
    report = ROOT / f'artifacts/{args.target}-report'
    require((report / 'index.html').is_file(), 'Generate the matching Allure report first')
    summary = json.loads((report / 'widgets/summary.json').read_text())['statistic']
    require(summary['total'] == len(results) and summary['passed'] == len(results),
            'Generated report is stale or has different statuses')
    # Additional scan when live credentials are available; never require them for offline verification.
    secrets = [os.getenv(key) for key in ('SHOP_EMAIL', 'SHOP_PASSWORD') if os.getenv(key)]
    for path in report.rglob('*'):
        if path.is_file() and path.suffix in {'.json', '.txt', '.html', '.js'}:
            text = path.read_text(errors='replace')
            require(not any(value in text for value in secrets), 'Credential disclosure in report')
    label = 'LOCAL CONTRACT — NOT live acceptance' if args.target == 'contract' else 'LIVE imodern.ru'
    print(f'{label}: {len(results)} passed; scope={args.scope}; report and privacy manifest verified.')


if __name__ == '__main__':
    main()
