"""Fail publication checks without printing sensitive values."""
import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    'credential': re.compile(r'(?i)\b(?:sk-(?:proj-|ant-)?[a-z0-9_-]{20,}|gh[pousr]_[a-z0-9_]{24,}|github_pat_[a-z0-9_]{24,}|KGAT_[a-z0-9_-]{16,}|xox[baprs]-[a-z0-9-]{20,}|AIza[a-z0-9_-]{28,})'),
    'private_key': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    'personal_windows_path': re.compile(r'(?i)[A-Z]:[\\/]+Users[\\/]+(?!USER(?:[\\/\s"\x27]|$))[^\\/\s"\x27]+'),
    'personal_email': re.compile(r'(?i)\b(?!redacted@example\.invalid|test@example\.com|example@example\.com)[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}'),
}
FORBIDDEN = {'.env', 'kaggle.json', 'access_token'}
BAD_EXT = {'.pt', '.pth', '.dll', '.so', '.dylib', '.pkl'}


def main() -> int:
    findings = []
    manifest = []
    candidates = None
    if (ROOT / '.git').exists():
        result = subprocess.run(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'], cwd=ROOT, capture_output=True, check=True)
        candidates = set(result.stdout.decode('utf-8').split('\0'))
    for path in sorted(ROOT.rglob('*'), key=lambda item: item.relative_to(ROOT).as_posix()):
        if not path.is_file() or any(x in {'.git', '__pycache__', '.venv', '.pytest_cache', 'build', 'dist'} or x.endswith('.egg-info') for x in path.relative_to(ROOT).parts):
            continue
        rel = path.relative_to(ROOT).as_posix()
        if candidates is not None and rel not in candidates:
            continue
        if rel == 'catalogs/publication/files.json':
            continue
        if path.name in FORBIDDEN or '.kaggle' in path.parts or path.suffix in BAD_EXT:
            findings.append({'path': rel, 'rule': 'forbidden_asset'})
        data = path.read_bytes()
        if len(data) > 10 * 2**20:
            findings.append({'path': rel, 'rule': 'unexpected_large_file'})
        if path.suffix != '.png':
            try:
                text = data.decode('utf-8')
            except UnicodeDecodeError:
                findings.append({'path': rel, 'rule': 'unreviewed_binary'})
                continue
            for label, pattern in PATTERNS.items():
                if pattern.search(text):
                    findings.append({'path': rel, 'rule': label})
            if path.suffix == '.json':
                try:
                    json.loads(text)
                except ValueError:
                    findings.append({'path': rel, 'rule': 'invalid_json'})
            if path.suffix == '.py':
                try:
                    ast.parse(text)
                except SyntaxError:
                    findings.append({'path': rel, 'rule': 'invalid_python'})
        manifest.append({'path': rel, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
    if findings:
        print(json.dumps({'status': 'FAIL', 'findings': findings}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({'status': 'PASS', 'files': len(manifest), 'bytes': sum(x['bytes'] for x in manifest)}))
    if '--manifest' in sys.argv:
        target = ROOT / 'catalogs/publication/files.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({'files': manifest}, ensure_ascii=False, indent=2), encoding='utf-8', newline='\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
