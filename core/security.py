"""Fail-closed diagnostics: never export raw browser state or exception messages."""
import hashlib
import json
import logging
import re
from threading import RLock


class Redactor:
    def __init__(self):
        self._values: set[str] = set()
        self._lock = RLock()

    def register(self, *values: str) -> None:
        with self._lock:
            self._values.update(v for v in values if v)

    def clean(self, text: object) -> str:
        result = str(text)
        with self._lock:
            for value in sorted(self._values, key=len, reverse=True):
                result = result.replace(value, "[REDACTED]")
        result = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[EMAIL]", result)
        result = re.sub(
            r"(?P<timestamp>\b\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}:\d{2}"
            r"(?:[.,]\d+)?(?:Z|[+-]\d{2}:\d{2})?)?\b)"
            r"|(?P<phone>(?<!\w)\+?\d[\d ()-]{8,}\d(?!\w))",
            lambda match: match['timestamp'] or '[PHONE]', result,
        )
        result = re.sub(
            r"(?i)((?:password|token|cookie|authorization)\s*[:=]\s*)[^\s,;]+",
            r"\1[REDACTED]", result,
        )
        return result

    def values(self) -> list[str]:
        with self._lock:
            return list(self._values)


redactor = Redactor()


class SafeFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redactor.clean(super().format(record))


def configure_logging(level: str, path, *, mode='a', logger_name='automation') -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(path, mode=mode, encoding="utf-8")
    handler.setFormatter(SafeFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger = logging.getLogger(logger_name)
    for existing in logger.handlers:
        existing.close()
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False


def audit_results(directory, target):
    """Bind a privacy audit to exact raw Allure artifacts while credentials are still in memory."""
    files, leaked = {}, []
    needles = [v for v in redactor.values() if len(v) >= 6]
    for path in directory.iterdir():
        if not path.is_file() or path.name == 'security-scan.json':
            continue
        content = path.read_bytes()
        files[path.name] = hashlib.sha256(content).hexdigest()
        if path.suffix in {'.json', '.txt', '.log', '.properties'}:
            text = content.decode('utf-8', errors='replace')
            if any(value in text for value in needles):
                leaked.append(path.name)
    manifest = {'target': target, 'status': 'clean' if not leaked else 'leak',
                'files_sha256': files, 'leaked_files': leaked,
                'registered_values_checked': len(needles)}
    (directory / 'security-scan.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    return not leaked
