"""Refresh compact official event metadata without account credentials or raw assets.

Only official HTTPS origins are fetched. Unreadable/challenged pages retain the
last reviewed facts and their old checked_at value. No HTML, cookies, player
contact details, card images, card tables, decks or credentials are persisted.
"""
from __future__ import annotations

import argparse
import ast
import concurrent.futures
from datetime import datetime, timezone
import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / 'docs/data/competition-updates.json'
ALLOWED_HOSTS = {'www.kaggle.com', 'championships.pokemon.com', 'www.pokemon.com'}
MAX_BYTES = 3 * 1024 * 1024
USER_AGENT = 'PTCG-Research-Kit/1.0 (+official-public-source-metadata)'
SOURCES = [
    ('ai-simulation', 'https://www.kaggle.com/competitions/pokemon-tcg-ai-battle', 'kaggle'),
    ('ai-strategy', 'https://www.kaggle.com/competitions/pokemon-tcg-ai-battle-challenge-strategy', 'kaggle'),
    ('ai-playground', 'https://www.kaggle.com/competitions/the-pokemon-company-ptcg-ai-battle-challenge-playground', 'kaggle'),
    ('worlds-tcg-2026', 'https://www.pokemon.com/uk/play-pokemon/worlds/2026/tcg-masters', 'worlds'),
    ('season-2027', 'https://championships.pokemon.com/en-us/about/2027-season-changes', 'season'),
    ('official-calendar', 'https://championships.pokemon.com/api/events.json?locale=en-us', 'calendar'),
]


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def safe_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != 'https' or parsed.hostname not in ALLOWED_HOSTS or parsed.username or parsed.password or parsed.port not in {None, 443}:
        raise ValueError('non-official or non-HTTPS URL')
    return url


class OfficialRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, newurl):
        safe_url(newurl)
        return super().redirect_request(request, response, code, message, headers, newurl)


class TextOnly(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in {'script', 'style'}:
            self.skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {'script', 'style'} and self.skip:
            self.skip -= 1

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(data)


def text_only(body: str) -> str:
    parser = TextOnly()
    parser.feed(body)
    return re.sub(r'\s+', ' ', ' '.join(parser.parts)).strip()


def championship_payload(body: str) -> dict:
    """Decode the official page's literal JSON, without executing JavaScript."""
    match = re.search(r"(?:let|var|const)\s+encodedData\s*=\s*('(?:\\.|[^'\\])*')", body)
    if not match:
        raise ValueError('official structured content missing')
    value = ast.literal_eval(match.group(1))
    if not isinstance(value, str):
        raise ValueError('invalid structured content')
    decoded = json.loads(html.unescape(value))
    if not isinstance(decoded, dict):
        raise ValueError('invalid structured content type')
    return decoded


def content_strings(value: object) -> list[str]:
    result: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {'title_s', 'topTitle_s', 'copy_html', 'metaTitle_s'} and isinstance(item, str):
                result.append(text_only(html.unescape(item)))
            elif isinstance(item, (dict, list)):
                result.extend(content_strings(item))
    elif isinstance(value, list):
        for item in value:
            result.extend(content_strings(item))
    return result


def calendar_items(payload: dict, checked_at: str) -> list[dict]:
    rows = payload.get('items')
    if not isinstance(rows, list) or not rows:
        raise ValueError('empty or changed calendar schema; previous events retained')
    output = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        name, relative = row.get('eventName_s'), row.get('uRL_s')
        if not isinstance(name, str) or not isinstance(relative, str):
            continue
        url = safe_url(urljoin('https://championships.pokemon.com', relative))
        if urlparse(url).hostname != 'championships.pokemon.com' or not urlparse(url).path.startswith('/en-us/events/'):
            continue
        output.append({
            'id': 'calendar-' + hashlib.sha256(url.encode()).hexdigest()[:12],
            'category': 'regional_calendar', 'title': html.unescape(name),
            'title_zh': html.unescape(name), 'url': url, 'status': 'reference',
            'summary_zh': '官方赛历条目；日期、报名、赛制以详情页为准。',
            'summary_en': 'Official calendar listing. Check event details for dates, registration and format.',
            'date_display': html.unescape(str(row.get('displayDateRange_s') or '')),
            'season': str(row.get('year_s') or ''),
            'location': html.unescape(str(row.get('eventLocation_s') or '')),
            'region': str(row.get('region_s') or ''),
            'event_type': str(row.get('type_s') or ''),
            'start_date': None, 'submission_deadline': None, 'end_date': None,
            'checked_at': checked_at, 'sync_status': 'ok', 'source_ids': ['official-calendar'],
            'date_note': 'Season year is not necessarily calendar year; display range is retained without guessing an ISO date.',
        })
    if not output:
        raise ValueError('no valid official calendar entries')
    return output[:100]


def read_source(source: tuple[str, str, str], timeout: int) -> dict:
    source_id, url, kind = source
    result = {'id': source_id, 'url': url, 'kind': kind, 'last_attempt_at': utcnow(), 'http_status': None}
    try:
        request = Request(safe_url(url), headers={'User-Agent': USER_AGENT, 'Accept': 'application/json,text/html;q=0.9'})
        with build_opener(OfficialRedirects()).open(request, timeout=timeout) as response:
            safe_url(response.url)
            body_bytes = response.read(MAX_BYTES + 1)
            result['http_status'] = response.status
        if len(body_bytes) > MAX_BYTES:
            raise ValueError('response exceeds compact metadata limit')
        body = body_bytes.decode('utf-8', errors='replace')
        if re.search(r'(?:pardon our interruption|access denied|request unsuccessful|verify you are human)', body, re.I):
            raise PermissionError('official page returned a challenge')
        if kind == 'calendar':
            result['_events'] = calendar_items(json.loads(body), result['last_attempt_at'])
            stable = [{key: value for key, value in item.items() if key not in {'checked_at'}} for item in result['_events']]
            fingerprint = json.dumps(stable, ensure_ascii=False, sort_keys=True)
        elif kind == 'season':
            structured = championship_payload(body)
            content = ' '.join(content_strings(structured.get('contentBlades_o', [])))
            if '2027' not in body or 'Championship' not in content or len(content) < 300:
                raise ValueError('season content could not be verified')
            result['_verified_text'] = content
            fingerprint = content
        elif kind == 'worlds':
            content = text_only(body)
            if not all(marker in content for marker in ['Andrew Hedrick', 'Masters Division Champion', 'Diego Cassiraga', 'Alakazam']):
                raise ValueError('historical result markers missing; review required')
            result['_verified_text'] = content
            fingerprint = content
        else:
            content = text_only(body)
            # A correct title in Kaggle's app shell is not a refreshed timeline.
            if len(content) < 900 or 'Final Submission Deadline' not in content:
                result.update(status='metadata_only', error='Public app shell; reviewed facts retained, timeline not refreshed.')
                return result
            result['_verified_text'] = content
            fingerprint = content
        result['content_sha256'] = hashlib.sha256(fingerprint.encode('utf-8')).hexdigest()
        result.update(status='ok', error=None, last_success_at=result['last_attempt_at'])
    except HTTPError as error:
        result.update(status='blocked' if error.code in {401, 403, 429} else 'unavailable', http_status=error.code, error=f'HTTP {error.code}; previous facts retained.')
    except PermissionError:
        result.update(status='blocked', error='Public access challenge; previous facts retained.')
    except (URLError, TimeoutError, OSError):
        result.update(status='unavailable', error='Network/TLS/timeout failure; previous facts retained.')
    except (ValueError, KeyError, TypeError, SyntaxError):
        result.update(status='unavailable', error='Source schema/content changed; previous facts retained pending review.')
    return result


def update_document(previous: dict, results: list[dict], now: str) -> dict:
    document = json.loads(json.dumps(previous))
    old_sources = {source['id']: source for source in previous.get('sources', [])}
    source_results = {source['id']: source for source in results}
    sources = []
    for result in results:
        old = old_sources.get(result['id'], {})
        clean = {key: value for key, value in result.items() if not key.startswith('_') and key != 'kind'}
        clean.setdefault('last_success_at', old.get('last_success_at'))
        if clean.get('content_sha256'):
            clean['last_changed_at'] = now if clean['content_sha256'] != old.get('content_sha256') else old.get('last_changed_at', now)
        else:
            clean['content_sha256'] = old.get('content_sha256')
            clean['last_changed_at'] = old.get('last_changed_at')
        sources.append(clean)
    items = []
    calendar = source_results.get('official-calendar', {})
    for item in previous.get('items', []):
        if item['id'].startswith('calendar-') and calendar.get('_events'):
            continue
        relevant = [source_results[sid] for sid in item.get('source_ids', []) if sid in source_results]
        if relevant and all(source['status'] == 'ok' for source in relevant):
            item['checked_at'], item['sync_status'] = now, 'ok'
        else:
            item['sync_status'] = 'retained'
        if item['id'] == 'ai-playground':
            text = source_results.get('ai-playground', {}).get('_verified_text', '')
            match = re.search(r'([A-Z][a-z]+ \d{1,2}, \d{4})\s*[-\u2013\u2014:]\s*Final Submission Deadline', text)
            if match:
                day = datetime.strptime(match.group(1), '%B %d, %Y').strftime('%Y-%m-%d')
                item['submission_deadline'] = day + 'T23:59:00Z'
                item['status'] = 'completed' if day < now[:10] else 'active'
        items.append(item)
    if calendar.get('_events'):
        items.extend(calendar['_events'])
    successes = sum(source['status'] == 'ok' for source in sources)
    document.update(schema_version=1, generated_at=now, status='ok' if successes == len(sources) else 'partial' if successes else 'unavailable', sources=sources, items=items)
    if successes:
        document['verified_at'] = now
    return document


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--timeout', type=int, default=15)
    args = parser.parse_args()
    previous = json.loads(args.output.read_text(encoding='utf-8'))
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        results = list(executor.map(lambda source: read_source(source, args.timeout), SOURCES))
    updated = update_document(previous, results, utcnow())
    payload = json.dumps(updated, ensure_ascii=False, indent=2) + '\n'
    json.loads(payload)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix('.tmp')
    temporary.write_text(payload, encoding='utf-8')
    temporary.replace(args.output)
    print(json.dumps({'status': updated['status'], 'sources': {source['id']: source['status'] for source in updated['sources']}, 'items': len(updated['items'])}))
    # Partial upstream availability is represented in the data, not hidden by a failed job.
    return 0


if __name__ == '__main__':
    sys.exit(main())
