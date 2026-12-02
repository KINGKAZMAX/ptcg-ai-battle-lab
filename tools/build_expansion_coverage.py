"""Join public deck variants to English expansion release dates and local card IDs."""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date, datetime
from html import unescape
from pathlib import Path
import re
import time
from http.client import IncompleteRead
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
SCHEDULE = 'https://press.pokemon.com/en/Items/Schedule/Pokemon-Trading-Card-Game?types=3'
# The two July 2025 expansions share a single official announcement.
RELEASES = {
    'SVI': ('Scarlet & Violet', 'Pokemon-TCG-Scarlet-Violet'),
    'PAL': ('Paldea Evolved', 'Pokemon-TCG-Scarlet-VioletPaldea-Evolved'),
    'TEF': ('Temporal Forces', 'Pokemon-TCG-Scarlet-VioletTemporal-Forces'),
    'TWM': ('Twilight Masquerade', 'Pokemon-TCG-Scarlet-VioletTwilight-Masquerade'),
    'SFA': ('Shrouded Fable', 'Pokemon-TCG-Scarlet-VioletShrouded-Fable'),
    'SCR': ('Stellar Crown', 'Pokemon-TCG-Scarlet-VioletStellar-Crown'),
    'SSP': ('Surging Sparks', 'Pokemon-TCG-Scarlet-VioletSurging-Sparks'),
    'PRE': ('Prismatic Evolutions', 'Pokemon-TCG-Scarlet-VioletPrismatic-Evolutions'),
    'JTG': ('Journey Together', 'Pokemon-TCG-Scarlet-Violet-Journey-Together'),
    'DRI': ('Destined Rivals', 'Pokemon-TCG-Scarlet-VioletDestined-Rivals'),
    'BLK': ('Black Bolt', 'Pokemon-TCG-Scarlet-VioletBlack-Bolt-and-Scarlet-VioletWhite-Flare'),
    'WHT': ('White Flare', 'Pokemon-TCG-Scarlet-VioletBlack-Bolt-and-Scarlet-VioletWhite-Flare'),
    'MEG': ('Mega Evolution', 'Pokemon-TCG-Mega-Evolution-49281'),
    'PFL': ('Phantasmal Flames', 'Pokemon-TCG-Mega-EvolutionPhantasmal-Flames'),
    'ASC': ('Ascended Heroes', 'Pokemon-TCG-Mega-EvolutionAscended-Heroes'),
    'POR': ('Perfect Order', 'Pokkemon-TCG-Mega-EvolutionPerfect-Order'),
}


def schedule_dates():
    request = Request(SCHEDULE, headers={'User-Agent': 'PTCG-Battle-Lab/1.0'})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=18) as response:
                html = response.read().decode('utf-8')
            break
        except (URLError, TimeoutError, ConnectionError, IncompleteRead) as error:
            if attempt == 2 or (isinstance(error, HTTPError) and error.code < 500):
                raise
            time.sleep(2 ** attempt)
    dates = {}
    for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>', html, re.I | re.S):
        link = re.search(r'href="(/en/products/[^"]+)"', row, re.I)
        value = re.search(r'<td class="td-date">\s*([^<]+?)\s*</td>', row, re.I)
        if link and value:
            try:
                released = datetime.strptime(unescape(value[1]).strip(), '%B %d, %Y').date()
            except ValueError:
                continue  # Some unrelated releases record only a quarter or year.
            dates[link[1].rsplit('/', 1)[-1]] = (released.isoformat(), urljoin(SCHEDULE, link[1]))
    return dates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cards', required=True, type=Path, help='Official local EN_Card_Data.csv')
    parser.add_argument('--out', required=True, type=Path, help='Output directory for JSON and CSV')
    parser.add_argument('--checked-date', type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    ids = {}
    with args.cards.open(encoding='utf-8-sig', newline='') as csv_file:
        for row in csv.DictReader(csv_file):
            if row['Card ID'].strip():
                card_id = int(row['Card ID'])
                code = row['Expansion'].strip()
                if card_id in ids and ids[card_id] != code:
                    raise ValueError(f'Ambiguous expansion for card ID {card_id}')
                ids[card_id] = code
    deck_dir = ROOT / 'docs/downloads/decks'
    manifest_path = deck_dir / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    counts = defaultdict(dict)
    distinct = defaultdict(set)
    for entry in manifest['items']:
        if entry['access'] != 'public_bundle':
            continue
        cards = [int(line) for line in (ROOT / 'docs' / entry['csv_path']).read_text().splitlines()]
        if len(cards) != 60:
            raise ValueError(f'Expected 60 cards in {entry["id"]}')
        for code, count in Counter(ids[card] for card in cards).items():
            counts[code][entry['id']] = count
        for card in cards:
            distinct[ids[card]].add(card)

    dates = schedule_dates()
    items = []
    for code, by_variant in counts.items():
        if code == 'SVE':
            name, release_date, source = 'Scarlet & Violet Energies', None, None
        else:
            name, slug = RELEASES[code]
            release_date, source = dates[slug]
        items.append({'code': code, 'name': name, 'release_date_na': release_date,
                      'source_url': source, 'unique_card_ids': len(distinct[code]),
                      'card_copies': sum(by_variant.values()), 'by_variant': dict(sorted(by_variant.items()))})
    items.sort(key=lambda row: (row['release_date_na'] or '9999', row['code']))
    data = {'schema_version': 1, 'checked_date': args.checked_date.isoformat(),
            'date_source': SCHEDULE, 'scope': 'English release schedule, North America. Public research deck variants only.',
            'catalog_source': 'Official local EN_Card_Data.csv; joined by integer Card ID; one expansion per ID.',
            'source_sha256': {'card_catalog': hashlib.sha256(args.cards.read_bytes()).hexdigest(),
                              'deck_manifest': hashlib.sha256(manifest_path.read_bytes()).hexdigest()},
            'items': items}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / 'expansion-coverage.json').write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    with (args.out / 'expansion-coverage.csv').open('w', encoding='utf-8', newline='') as output:
        writer = csv.writer(output, lineterminator='\n')
        writer.writerow(['code', 'name', 'release_date_na', 'variant_id', 'card_copies', 'source_url'])
        for row in items:
            for variant, copies in row['by_variant'].items():
                writer.writerow([row['code'], row['name'], row['release_date_na'], variant, copies, row['source_url']])
    print(f'{len(items)} groups, {sum(row["card_copies"] for row in items)} deck slots')


if __name__ == '__main__':
    main()
