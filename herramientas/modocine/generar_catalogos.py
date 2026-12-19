#!/usr/bin/env python3
"""Publica solo metadatos de fichas; nunca almacena sesiones ni enlaces temporales."""
from __future__ import annotations
import argparse
import html.parser
import json
import os
from pathlib import Path
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = 'https://modocineplus.com'
KINDS = {'movie': ('peliculas', 'peliculas.json'), 'serie': ('series', 'series.json')}
MAX_BYTES = 3 * 1024 * 1024
MAX_PAGES = 1500


def url_allowed(url: str, kind: str) -> bool:
    try:
        u = urllib.parse.urlsplit(url)
        prefix = '/pelicula/' if kind == 'movie' else '/serie/'
        return (u.scheme == 'https' and u.hostname == 'modocineplus.com' and u.port in (None, 443)
                and not u.username and not u.password and not u.query and not u.fragment
                and u.path.startswith(prefix) and len(u.path.split('/')) == 3 and bool(u.path.split('/')[-1]))
    except (ValueError, TypeError, AttributeError):
        return False


def picture(value: str) -> str:
    try:
        u = urllib.parse.urlsplit(value)
        if (u.scheme == 'https' and u.hostname == 'image.tmdb.org' and u.port in (None, 443)
                and not u.username and not u.password and not u.query and not u.fragment):
            return u.geturl()
    except (ValueError, TypeError, AttributeError):
        pass
    return ''


class Listing(html.parser.HTMLParser):
    def __init__(self, kind: str):
        super().__init__(convert_charrefs=True)
        self.kind = kind
        self.rows = []
        self.card = None
        self.title = False
        self.meta_depth = 0
        self.lead_depth = 0
        self.lead = []
        self.next = None

    def handle_starttag(self, tag, attrs):
        d = dict(attrs); classes = set(d.get('class', '').split())
        if tag == 'a' and 'next' in d.get('rel', '').split():
            self.next = d.get('href')
        if tag == 'p' and 'lead' in classes:
            self.lead_depth = 1
        elif self.lead_depth and tag not in ('img', 'br', 'input', 'source', 'meta', 'link'):
            self.lead_depth += 1
        if tag == 'a' and 'cd' in classes and self.card is None:
            self.card = {'href': d.get('href', ''), 'title': [], 'meta': [], 'image': ''}
        elif self.card is not None:
            if tag == 'span' and 'cd-t' in classes:
                self.title = True
            if tag == 'span' and 'cd-m' in classes:
                self.meta_depth = 1
            elif self.meta_depth and tag not in ('img', 'br', 'input', 'source', 'meta', 'link'):
                self.meta_depth += 1
            if tag == 'img' and not self.card['image']:
                source = d.get('srcset', '').split(',')[0].strip().split(' ')[0] or d.get('src', '')
                self.card['image'] = picture(source)

    def handle_endtag(self, tag):
        if self.lead_depth:
            self.lead_depth -= 1
        if self.card is not None:
            if self.meta_depth:
                self.meta_depth -= 1
            if tag == 'span' and self.title:
                self.title = False
            if tag == 'a':
                title = ' '.join(''.join(self.card['title']).split())
                meta = ' '.join(' '.join(self.card['meta']).split())
                url = urllib.parse.urljoin(BASE, self.card['href'])
                year = re.search(r'(?<!\d)(18\d{2}|19\d{2}|20\d{2}|21\d{2})(?!\d)', meta)
                rating = re.search(r'(?<!\d)(\d{1,3})\s*%', meta)
                score = int(rating.group(1)) / 10 if rating and int(rating.group(1)) <= 100 else None
                if title and len(title) <= 300 and url_allowed(url, self.kind):
                    self.rows.append({'titulo': title, 'url': url, 'imagen': self.card['image'],
                                      'anio': int(year.group(1)) if year else None, 'puntuacion': score})
                self.card = None; self.title = False; self.meta_depth = 0

    def handle_data(self, data):
        if self.lead_depth:
            self.lead.append(data)
        if self.card is not None:
            if self.title: self.card['title'].append(data)
            if self.meta_depth: self.card['meta'].append(data)

    def declared_total(self):
        m = re.search(r'([\d.,]+)\s+t[ií]tulos', ' '.join(self.lead), re.I)
        return int(re.sub(r'\D', '', m.group(1))) if m else None


class SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlsplit(newurl)
        if u.scheme != 'https' or u.hostname != 'modocineplus.com' or u.port not in (None, 443) or u.username or u.password:
            raise ValueError('Redirección a un origen inesperado')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_page(url: str) -> str:
    req = urllib.request.Request(url, headers={'User-Agent': 'ModoCineCatalog/1.0', 'Accept': 'text/html'})
    opener = urllib.request.build_opener(SameHostRedirect())
    for attempt in range(3):
        try:
            with opener.open(req, timeout=30) as response:
                data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES: raise ValueError('Página demasiado grande')
            return data.decode('utf-8', errors='replace')
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
            # Respetar rechazos y límites del servidor; conservar la publicación anterior.
            if isinstance(exc, urllib.error.HTTPError) and exc.code not in (500, 502, 503, 504): raise
            if attempt == 2: raise
            time.sleep(3 * (attempt + 1))
    raise RuntimeError('No se pudo descargar la página')


def existing_file(folder: Path, kind: str):
    try:
        raw = json.loads((folder / KINDS[kind][1]).read_text(encoding='utf-8'))
        items = raw.get('items')
        if raw.get('version') != 1 or raw.get('tipo') != kind or not isinstance(items, list) or not items:
            return None
        clean = []; seen = set()
        for row in items:
            if not isinstance(row, dict) or not isinstance(row.get('titulo'), str): return None
            title = row['titulo'].strip(); url = row.get('url', ''); img = row.get('imagen', '')
            if not title or len(title) > 300 or not url_allowed(url, kind) or url in seen: return None
            if not isinstance(img, str) or (img and not picture(img)): return None
            year = row.get('anio'); rating = row.get('puntuacion')
            if year is not None and (not isinstance(year, int) or isinstance(year, bool) or not 1888 <= year <= 2200): return None
            if rating is not None and (not isinstance(rating, (int, float)) or isinstance(rating, bool) or not 0 <= rating <= 10): return None
            seen.add(url)
            clean.append({'titulo': title, 'url': url, 'imagen': img, 'anio': year, 'puntuacion': rating})
        return clean
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def collect(kind: str, previous=None, full=False, fetch=fetch_page, pause=time.sleep, delay=1.0, incremental_pages=10):
    root = KINDS[kind][0]
    full = full or not previous
    page = 1; expected = None; results = []; seen = set(); fingerprints = set(); complete = False
    while page <= MAX_PAGES:
        url = f'{BASE}/{root}' + ('' if page == 1 else f'/page/{page}')
        parser = Listing(kind); parser.feed(fetch(url)); parser.close()
        if not parser.rows: raise ValueError(f'No se reconocieron tarjetas en {root}, página {page}')
        if page == 1 or page % 25 == 0:
            print(f'{root}: página {page} procesada', flush=True)
        if page == 1:
            expected = parser.declared_total()
            if not expected or expected < len(parser.rows): raise ValueError(f'No se confirmó el total de {root}')
            if previous and not full and len(previous) < expected * 0.85:
                raise ValueError(f'La copia de {root} está incompleta; necesitás una actualización completa')
        fingerprint = tuple(row['url'] for row in parser.rows)
        if fingerprint in fingerprints: raise ValueError(f'Página repetida en {root}')
        fingerprints.add(fingerprint)
        for row in parser.rows:
            if row['url'] not in seen: seen.add(row['url']); results.append(row)
        if not parser.next:
            complete = True; break
        nxt = urllib.parse.urlsplit(urllib.parse.urljoin(BASE, parser.next))
        if nxt.scheme != 'https' or nxt.hostname != 'modocineplus.com' or nxt.port not in (None, 443) or nxt.query or nxt.fragment or nxt.path != f'/{root}/page/{page + 1}':
            raise ValueError(f'Paginación inesperada en {root}')
        if not full and page >= incremental_pages: break
        page += 1
        if delay: pause(delay)
    if page > MAX_PAGES: raise ValueError(f'Demasiadas páginas en {root}')
    if full or complete:
        if len(results) < expected * 0.95 or len(results) > expected * 1.05:
            raise ValueError(f'Catálogo incompleto o cambiante en {root}: {len(results)} de {expected}')
    else:
        for row in previous:
            if row['url'] not in seen: seen.add(row['url']); results.append(row)
    return {'version': 1, 'tipo': kind, 'items': results}


def write_catalogs(destination: Path, previous_dir: Path, full=False, fetch=fetch_page, pause=time.sleep, delay=1.0):
    # No se reemplaza ningún resultado hasta que ambos catálogos hayan sido validados.
    previous = {kind: existing_file(previous_dir, kind) for kind in KINDS}
    docs = {KINDS[kind][1]: collect(kind, previous[kind], full, fetch, pause, delay) for kind in KINDS}
    destination.mkdir(parents=True, exist_ok=True); temporary = []
    try:
        for name, doc in docs.items():
            with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=destination, delete=False) as f:
                json.dump(doc, f, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
                f.write('\n'); temporary.append((Path(f.name), destination / name))
        for tmp, target in temporary: os.replace(tmp, target)
    finally:
        for tmp, _ in temporary: tmp.unlink(missing_ok=True)
    return {name: len(doc['items']) for name, doc in docs.items()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--destino', type=Path, default=Path('catalogos'))
    parser.add_argument('--anteriores', type=Path, default=Path('anteriores'))
    parser.add_argument('--completo', action='store_true')
    parser.add_argument('--pausa', type=float, default=1.0)
    args = parser.parse_args()
    if args.pausa < 0.5: parser.error('La pausa mínima entre páginas es 0.5 segundos')
    for name, count in write_catalogs(args.destino, args.anteriores, args.completo, delay=args.pausa).items():
        print(f'{name}: {count} títulos')
