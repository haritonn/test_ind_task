"""Run one expected failure, generate Allure, and verify the screenshot is really attached."""
import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys

from core.config import ROOT
from core.models import require

RESULTS = ROOT / 'artifacts/failure-demo-results'
REPORT = ROOT / 'artifacts/failure-demo-report'


def attachments(node):
    if isinstance(node, dict):
        if node.get('type') == 'image/png' and 'source' in node:
            yield node
        for value in node.values():
            yield from attachments(value)
    elif isinstance(node, list):
        for value in node:
            yield from attachments(value)


def verify():
    results = [json.loads(path.read_text()) for path in RESULTS.glob('*-result.json')]
    require(len(results) == 1 and results[0]['status'] == 'failed',
            'Failure demo must contain exactly one FAILED test, not a setup error or pass')
    require('DEMO-FAIL-01' in results[0]['name'], 'Unexpected failure-demo test')
    images = [a for a in attachments(results[0]) if a['name'] == 'failure-sanitized']
    require(bool(images), 'The normal failure hook did not attach a PNG screenshot')
    for image in images:
        data = (RESULTS / image['source']).read_bytes()
        require(data.startswith(b'\x89PNG\r\n\x1a\n') and len(data) > 24, 'Invalid PNG attachment')
        width, height = struct.unpack('>II', data[16:24])
        require(width > 0 and height > 0, 'Screenshot has invalid dimensions')
    audit = json.loads((RESULTS / 'security-scan.json').read_text())
    require(audit['status'] == 'clean', 'Failure demo privacy audit did not pass')
    for name, expected in audit['files_sha256'].items():
        require(hashlib.sha256((RESULTS / name).read_bytes()).hexdigest() == expected,
                'Failure-demo artifact changed after privacy audit')
    require((REPORT / 'index.html').is_file(), 'Failure-demo Allure report is missing')
    stats = json.loads((REPORT / 'widgets/summary.json').read_text())['statistic']
    require(stats['total'] == 1 and stats['failed'] == 1, 'Allure does not show the expected failure')
    cases = [json.loads(path.read_text()) for path in (REPORT / 'data/test-cases').glob('*.json')]
    require(len(cases) == 1 and cases[0]['status'] == 'failed', 'Failed test is missing from report')
    report_images = [a for a in attachments(cases[0]) if a['name'] == 'failure-sanitized']
    require(bool(report_images), 'Generated report does not reference the screenshot')
    for image in report_images:
        data = (REPORT / 'data/attachments' / image['source']).read_bytes()
        require(data.startswith(b'\x89PNG\r\n\x1a\n'), 'Screenshot is missing from generated report')
    print('Verified: 1 FAILED test, PNG screenshot in results AND Allure report; '
          'privacy audit clean.')


def combine_with_baucenter():
    """Merge fresh source results, keeping LIVE checks distinct from the LOCAL failure demo."""
    live = ROOT / 'artifacts/baucenter-results'
    live_cases = [json.loads(path.read_text()) for path in live.glob('*-result.json')]
    require(bool(live_cases), 'No Baucenter results: run make demo first')
    merged = ROOT / 'artifacts/baucenter-demo-results'
    if merged.exists():
        shutil.rmtree(merged)
    merged.mkdir(parents=True)
    for source in (live, RESULTS):
        for path in source.iterdir():
            # Individual privacy manifests cover their source directories, not the merged copy.
            if path.is_file() and path.name not in {'environment.properties', 'security-scan.json'}:
                destination = merged / path.name
                require(not destination.exists(), 'Conflicting Allure artifact filenames')
                shutil.copy2(path, destination)
    (merged / 'environment.properties').write_text(
        'Target=LIVE baucenter.ru + LOCAL screenshot check\n'
        f'LIVE.checks={len(live_cases)}\n'
        'LOCAL.failure.demo=DEMO-FAIL-01\n', encoding='utf-8')
    report = ROOT / 'artifacts/baucenter-report'
    subprocess.run(['npm', 'exec', '--', 'allure', 'generate', str(merged),
                    '--clean', '-o', str(report)], cwd=ROOT, check=True)
    stats = json.loads((report / 'widgets/summary.json').read_text())['statistic']
    require(stats['total'] == len(live_cases) + 1, 'Combined report is missing checks')
    cases = [json.loads(path.read_text()) for path in (report / 'data/test-cases').glob('*.json')]
    demos = [case for case in cases if 'DEMO-FAIL-01' in case['name']]
    require(len(demos) == 1 and demos[0]['status'] == 'failed', 'Screenshot check is missing')
    images = [a for a in attachments(demos[0]) if a['name'] == 'failure-sanitized']
    require(bool(images), 'Combined report is missing the failure screenshot')
    for image in images:
        data = (report / 'data/attachments' / image['source']).read_bytes()
        require(data.startswith(b'\x89PNG\r\n\x1a\n'), 'Combined report PNG is missing or invalid')
    # Preserve the ordinary test statuses.
    ordinary_ok = all(case['status'] == 'passed' for case in live_cases)
    require(stats['failed'] == sum(case['status'] == 'failed' for case in live_cases) + 1,
            'Combined report altered failure statuses')
    print(f'Combined report verified: {len(live_cases)} LIVE checks + '
          'DEMO-FAIL-01 with PNG. Open: make demo-open')
    return 0 if ordinary_ok else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--with-baucenter', action='store_true',
                        help='Also merge into the common make demo / make demo-open report')
    args = parser.parse_args()
    # Keep separate source results for the screenshot check.
    env = {**os.environ, 'HEADLESS': 'true', 'SLOW_MO_MS': '0'}
    result = subprocess.run([
        sys.executable, '-m', 'pytest', 'autotest/demo_failure.py', '--target=contract',
        '--alluredir=' + str(RESULTS), '--clean-alluredir',
    ], cwd=ROOT, env=env, check=False)
    require(result.returncode == 1, 'Demo expected pytest exit 1; another outcome is not accepted')
    subprocess.run(['npm', 'run', 'report:failure'], cwd=ROOT, check=True)
    verify()
    if args.with_baucenter:
        return combine_with_baucenter()
    print('Open: make demo-failure-open')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
