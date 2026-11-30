"""Download official data locally; never publish or submit anything.

Run --help. Credentials remain in Kaggle's normal external configuration.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPETITION = 'pokemon-tcg-ai-battle'


def run(args: list[str]) -> None:
    subprocess.run(['kaggle', *args], check=True)


def extract_safe(archive: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        for member in zf.infolist():
            target = (dest / member.filename).resolve()
            if not target.is_relative_to(dest.resolve()):
                raise ValueError('unsafe archive member')
            if (member.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('archive symlinks are not accepted')
        zf.extractall(dest)


def install_engine(download: Path, project: Path) -> dict:
    # The official ZIP has changed nesting over time. Find its package by API.
    matches = sorted(download.rglob('cg/api.py'), key=lambda p: len(p.parts))
    if not matches:
        for archive in download.rglob('*.zip'):
            if archive.name == f'{COMPETITION}.zip':
                continue
            if 'sample' in archive.name.lower() or 'submission' in archive.name.lower():
                extract_safe(archive, archive.with_suffix(''))
        matches = sorted(download.rglob('cg/api.py'), key=lambda p: len(p.parts))
    if not matches:
        raise RuntimeError('No cg/api.py found; inspect the downloaded official bundle layout.')
    cg = matches[0].parent
    target = project / 'data/sim/sample_submission/cg'
    shutil.copytree(cg, target, dirs_exist_ok=True)
    cardfiles = sorted(download.rglob('EN_Card_Data.csv'), key=lambda p: len(p.parts))
    if cardfiles:
        for dest in [project / 'data/EN_Card_Data.csv', target.parent / 'EN_Card_Data.csv', target / 'EN_Card_Data.csv']:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cardfiles[0], dest)
    return {'cg': target.relative_to(ROOT).as_posix(), 'card_csv_found': bool(cardfiles)}


def materialize_pilot(notebook_dir: Path, project: Path, slug: str) -> None:
    """Extract a locally downloaded official main cell; generated file is ignored."""
    config = {
        'a-sample-rule-based-agent-dragapult-ex-deck': ('dragapult_agent', 'DRAGAPULT_DECK', 'dragapult_ex_sample'),
        'a-sample-rule-based-agent-iono-s-deck': ('iono_agent', 'IONO_DECK', 'real_iono'),
        'a-sample-rule-based-agent-mega-abomasnow-ex-deck': ('abomasnow_agent', 'ABOMASNOW_DECK', 'official_abomasnow_original'),
    }
    if slug not in config:
        return
    module, env_name, deck = config[slug]
    for path in notebook_dir.glob('*.ipynb'):
        nb = json.loads(path.read_text(encoding='utf-8'))
        for cell in nb.get('cells', []):
            source = ''.join(cell.get('source', []))
            if cell.get('cell_type') != 'code' or not source.lstrip().startswith('%%writefile main.py'):
                continue
            body = source.split('\n', 1)[1]
            replacement = (
                f'file_path = __import__("os").environ.get("{env_name}") or '
                f'str(__import__("pathlib").Path(__file__).resolve().parents[1] / "agent_decks/{deck}.csv")'
            )
            body, count = re.subn(r'file_path\s*=\s*[\x27"]deck\.csv[\x27"]', lambda _: replacement, body, count=1)
            if count != 1:
                raise RuntimeError(f'{slug}: notebook layout changed; inspect the official source before adapting.')
            header = f'# Local official download: kiyotah/{slug}; not part of the public Git tree.\n'
            (project / f'agent/{module}.py').write_text(header + body, encoding='utf-8')
            return
    raise RuntimeError(f'{slug}: no main.py writefile cell found.')


def restore_starter_decks(dest: Path, project: Path) -> None:
    recipes = json.loads((ROOT / 'catalogs/sources/official-deck-restore.json').read_text(encoding='utf-8'))['entries']
    for recipe in recipes:
        target = ROOT / recipe['target']
        if target.exists():
            if hashlib.sha256(target.read_bytes()).hexdigest() != recipe['sha256']:
                raise RuntimeError(f'{target.name}: local file differs; keep it and choose a clean restore location. No overwrite performed.')
            continue
        dataset = recipe['dataset']
        folder = dest / dataset.split('/')[-1]
        folder.mkdir(parents=True, exist_ok=True)
        run(['datasets', 'download', '-d', dataset, '-p', str(folder)])
        for archive in folder.glob('*.zip'):
            extract_safe(archive, folder / 'unpacked')
        candidates = sorted(folder.rglob('deck.csv'))
        if not candidates:
            raise RuntimeError(f'{dataset}: deck.csv not found.')
        if hashlib.sha256(candidates[0].read_bytes()).hexdigest() != recipe['sha256']:
            raise RuntimeError(f'{dataset}: upstream content changed. Review and update the source registry before restoring.')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(candidates[0], target)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('kind', choices=['engine', 'episode-index', 'leaderboard', 'starter-notebooks'])
    ap.add_argument('--rules-accepted', action='store_true', help='You have read and accepted the official rules on Kaggle.')
    ap.add_argument('--dest', type=Path, default=ROOT / 'data/local/official')
    args = ap.parse_args()
    if not args.rules_accepted:
        ap.error('Read and accept the official Kaggle rules first, then pass --rules-accepted.')
    dest = args.dest.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    details = {}
    if args.kind == 'engine':
        run(['competitions', 'download', '-c', COMPETITION, '-p', str(dest)])
        extract_safe(dest / f'{COMPETITION}.zip', dest / 'competition')
        details = install_engine(dest / 'competition', ROOT / 'source/project')
    elif args.kind == 'episode-index':
        run(['datasets', 'download', '-d', 'kaggle/pokemon-tcg-ai-battle-episodes-index', '-p', str(dest)])
        for archive in dest.glob('*.zip'):
            extract_safe(archive, dest / archive.stem)
    elif args.kind == 'leaderboard':
        run(['competitions', 'leaderboard', '-c', COMPETITION, '--download', '-p', str(dest)])
    else:
        project = ROOT / 'source/project'
        restore_starter_decks(dest / 'decks', project)
        for slug in [
            'reinforcement-learning-and-mcts-sample-code',
            'a-sample-rule-based-agent-mega-lucario-ex-deck',
            'a-sample-rule-based-agent-dragapult-ex-deck',
            'a-sample-rule-based-agent-iono-s-deck',
            'a-sample-rule-based-agent-mega-abomasnow-ex-deck',
        ]:
            run(['kernels', 'pull', f'kiyotah/{slug}', '-p', str(dest / slug), '-m'])
            materialize_pilot(dest / slug, project, slug)
    manifest = []
    for path in sorted(dest.rglob('*')):
        if path.is_file() and path.name != 'download-manifest.json':
            digest = hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(2**20), b''):
                    digest.update(chunk)
            manifest.append({'path': path.relative_to(dest).as_posix(), 'bytes': path.stat().st_size, 'sha256': digest.hexdigest()})
    (dest / 'download-manifest.json').write_text(json.dumps({'kind': args.kind, 'details': details, 'files': manifest}, indent=2), encoding='utf-8')
    print(json.dumps({'kind': args.kind, 'files': len(manifest), **details}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
