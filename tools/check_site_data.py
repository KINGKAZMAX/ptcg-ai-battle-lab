"""Check the public site's local sources and stable browsing keys."""

import collections
import csv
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


def check_deck_covers(decks):
    covers = load('deck-covers')['items']
    assert set(covers) == {deck['id'] for deck in decks}, 'Each deck needs its own cover record'
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    gallery = readme.split('<!-- deck-gallery:start -->')[1].split('<!-- deck-gallery:end -->')[0]
    for deck in decks:
        cover = covers[deck['id']]
        assert cover['alt'] and cover['label'], deck['id']
        for field in ('src', 'source_url'):
            parsed = urlparse(cover[field])
            allowed = ('pokemon.com', 'pokemon.co.jp', 'pokemon-card.com', 'portal-pokemon.com')
            assert parsed.scheme == 'https' and any(
                parsed.hostname == host or (parsed.hostname or '').endswith('.' + host)
                for host in allowed
            ), cover[field]
        assert f'#deck/{deck["id"]}"' in gallery and cover['src'] in gallery, deck['id']


def check_downloads(decks):
    downloads = load('deck-downloads')
    manifest = json.loads((DOCS / downloads['manifest_path']).read_text(encoding='utf-8'))
    batch = json.loads((DOCS / downloads['batch_path']).read_text(encoding='utf-8'))['decks']
    unique(batch, 'id')
    unique(manifest['items'], 'id')
    unique(downloads['items'], 'id')
    entries = {item['id']: item for item in manifest['items']}
    ui = {item['id']: item for item in downloads['items']}
    package = {item['id']: item for item in batch}
    assert set(entries) == set(ui)
    assert {entry['deck_id'] for entry in entries.values()} == {deck['id'] for deck in decks}
    assert set(package) == {key for key, item in entries.items() if item['access'] == 'public_bundle'}
    for key, entry in entries.items():
        assert ui[key]['sha256'] == entry['sha256'] and ui[key]['csv_path'] == entry['csv_path'], key
        if entry['access'] == 'official_local':
            assert not entry['csv_path'] and not entry['bundle_path'] and entry['source_url'], key
            continue
        csv = (DOCS / entry['csv_path']).read_bytes()
        assert (ROOT / entry['source_path']).is_file(), key
        assert hashlib.sha256(csv).hexdigest() == entry['sha256'] == package[key]['sha256'], key
        cards = list(map(int, csv.splitlines()))
        assert len(cards) == 60 and cards == package[key]['cards'], key
        assert collections.Counter(cards) == {row['id']: row['count'] for row in entry['composition']}, key


def csv_rows(filename):
    with (DOCS / 'data' / filename).open(encoding='utf-8-sig', newline='') as source:
        return list(csv.DictReader(source))


def check_research_tables(decks):
    report = load('expansion-coverage')
    expansion = report['items']
    assert report['source_sha256']['deck_manifest'] == hashlib.sha256(
        (DOCS / 'downloads/decks/manifest.json').read_bytes()).hexdigest()
    unique(expansion, 'code')
    public = {row['id'] for row in load('deck-downloads')['items'] if row['access'] == 'public_bundle'}
    coverage = {}
    totals = collections.Counter()
    for group in expansion:
        counts = group['by_variant']
        assert 0 < group['unique_card_ids'] <= group['card_copies'] == sum(counts.values())
        assert all(key in public and count > 0 for key, count in counts.items())
        totals.update(counts)
        coverage.update({(group['code'], key): count for key, count in counts.items()})
    assert totals == {key: 60 for key in public}
    rows = csv_rows('expansion-coverage.csv')
    assert len(rows) == len(coverage)
    assert coverage == {(r['code'], r['variant_id']): int(r['card_copies']) for r in rows}

    cards = load('deck-card-index')['items']
    unique(cards, 'id')
    assert {deck_id for card in cards for deck_id in card['deck_ids']} == {deck['id'] for deck in decks}
    exported = csv_rows('deck-card-index.csv')
    assert len(exported) == len(cards)
    by_id = {row['id']: row for row in exported}
    assert set(by_id) == {row['id'] for row in cards}
    for card in cards:
        assert int(card['simulator_card_id']) > 0 and card['official_url'].startswith('https://'), card['id']
        for field in ('simulator_card_id', 'expansion', 'collector_number', 'official_url', 'verification_status'):
            assert by_id[card['id']][field] == str(card[field]), card['id']

    history = load('worlds-masters-history')
    source_urls = {source['url'] for source in history['sources']}
    for event in history['events']:
        assert event['division'] == 'Masters' and event['start_date'] <= event['end_date']
        assert [row['placement'] for row in event['top8']] == list(range(1, 9))
        for row in event['top8']:
            assert row['public_display_name'] and row['source_url'] in source_urls
            if row['deck_archetype']:
                assert row['deck_source_url'] in source_urls
    laic = csv_rows('laic-2027-tcg-masters-top10.csv')
    assert [int(row['place']) for row in laic] == list(range(1, 11))
    assert all(row['division'] == 'TCG Masters' and
               all(int(row[field]) >= 0 for field in ('wins', 'losses', 'ties')) for row in laic)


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
    check_deck_covers(decks)
    check_downloads(decks)
    check_research_tables(decks)
    for deck in decks:
        for key in ('file', 'agent'):
            if key in deck:
                assert (ROOT / deck[key]).is_file(), deck[key]
        if 'file' in deck:
            actual = collections.Counter(map(int, (ROOT / deck['file']).read_text(encoding='utf-8').splitlines()))
            assert sum(actual.values()) == 60, deck['id']
            assert actual == {card['id']: card['count'] for card in deck['composition']}, deck['id']
            signature = {'crustle': {344, 345, 414}, 'grimmsnarl': {646, 647, 648}}
            assert signature.get(deck['id'], set()) <= set(actual), deck['id']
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
