"""Check the public site's local sources and stable browsing keys."""

import collections
import hashlib
import json
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'docs'


def load(name):
    return json.loads((DOCS / 'data' / f'{name}.json').read_text(encoding='utf-8'))


def unique(rows, field):
    values = [row[field] for row in rows]
    assert len(values) == len(set(values)), f'Duplicate {field}'


def main():
    decks = load('deck-atlas')['items']
    gallery = load('evidence-gallery')['items']
    workflows = load('agent-workflows')['items']
    official = load('official-databases')
    events = load('competition-updates')['items']
    cover = load('official-cover')
    assert urlparse(cover['src']).scheme == 'https'
    for rows in (decks, gallery, workflows, official['items'], events):
        unique(rows, 'id')
    for rows in (decks, gallery):
        assert sorted(row['order'] for row in rows) == list(range(1, len(rows) + 1))
    for deck in decks:
        for key in ('file', 'agent'):
            if key in deck:
                assert (ROOT / deck[key]).is_file(), deck[key]
        if 'file' in deck:
            actual = collections.Counter(map(int, (ROOT / deck['file']).read_text(encoding='utf-8').splitlines()))
            assert sum(actual.values()) == 60, deck['id']
            assert actual == {card['id']: card['count'] for card in deck['composition']}, deck['id']
    for item in gallery:
        image = DOCS / item['src']
        assert hashlib.sha256(image.read_bytes()).hexdigest() == item['sha256'], item['id']
    for item in workflows:
        assert (ROOT / item['doc_path']).is_file(), item['doc_path']
    for category in official['categories']:
        assert (DOCS / 'official' / category['dir'] / 'README.md').is_file(), category['dir']
    for item in official['items']:
        assert urlparse(item['url']).scheme == 'https', item['id']
        if 'local' in item:
            assert (ROOT / item['local']).is_file(), item['local']
    print(f'Checked {len(decks)} decks, {len(official["items"])} official sources, '
          f'{len(events)} events, {len(workflows)} workflows and {len(gallery)} visuals.')


if __name__ == '__main__':
    main()
