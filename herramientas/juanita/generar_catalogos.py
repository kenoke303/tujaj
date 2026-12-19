#!/usr/bin/env python3
"""Exporta los catálogos públicos como JSON separados. No extrae videos ni credenciales."""
from __future__ import annotations
import json
import os
import pathlib
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = 'https://pelisjuanita.org'
MAX_BYTES = 8 * 1024 * 1024
MAX_PAGES = 1000
KINDS = {'movie': 'peliculas.json', 'serie': 'series.json'}


def fetch_json(url: str):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'SuffixedCatalog/1.0'})
            with urllib.request.urlopen(req, timeout=25) as response:
                end = urllib.parse.urlsplit(response.geturl())
                if end.scheme != 'https' or end.hostname != 'pelisjuanita.org':
                    raise ValueError('El catálogo redirigió a un origen no esperado')
                data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ValueError('La página del catálogo es demasiado grande')
            return json.loads(data)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
            if isinstance(exc, urllib.error.HTTPError) and exc.code not in (429, 500, 502, 503, 504):
                raise
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError('No se pudo descargar el catálogo')


def clean_item(item, kind):
    if not isinstance(item, dict) or item.get('kind') != kind:
        return None
    title, path, poster = item.get('title'), item.get('url'), item.get('poster_path')
    prefix = '/pelicula/' if kind == 'movie' else '/serie/'
    if not isinstance(title, str) or not title.strip() or len(title) > 300:
        return None
    if not isinstance(path, str) or not path.startswith(prefix):
        return None
    u = urllib.parse.urlsplit(urllib.parse.urljoin(BASE, path))
    if u.scheme != 'https' or u.hostname != 'pelisjuanita.org' or u.query or u.fragment:
        return None
    image = ''
    if isinstance(poster, str) and poster.startswith('/') and not poster.startswith('//'):
        p = urllib.parse.urlsplit('https://image.tmdb.org/t/p/w342' + poster)
        if p.hostname == 'image.tmdb.org' and not p.query and not p.fragment:
            image = p.geturl()
    year = item.get('year')
    if not isinstance(year, int) or isinstance(year, bool) or year < 1888 or year > 2200:
        year = None
    rating = item.get('vote_average')
    if not isinstance(rating, (int, float)) or isinstance(rating, bool) or not 0 < rating <= 10:
        rating = None
    return {'titulo': title.strip(), 'url': u.geturl(), 'imagen': image, 'anio': year, 'puntuacion': rating}


def collect(kind, fetch=fetch_json, pause=time.sleep):
    if kind not in KINDS:
        raise ValueError('Categoría inválida')
    result, seen, fingerprints = [], set(), set()
    for page in range(1, MAX_PAGES + 1):
        query = urllib.parse.urlencode({'kind': kind, 'order': 'recent', 'limit': '48', 'page': page})
        data = fetch(BASE + '/api/rest/v1/listing?' + query)
        if not isinstance(data, dict) or data.get('kind') != kind or not isinstance(data.get('items'), list):
            raise ValueError('La página no coincide con la categoría solicitada')
        pagination = data.get('pagination')
        if not isinstance(pagination, dict) or pagination.get('page') != page or not isinstance(pagination.get('has_next'), bool):
            raise ValueError('La fuente no confirmó la paginación')
        rows = [r for x in data['items'] if (r := clean_item(x, kind)) is not None]
        if data['items'] and not rows:
            raise ValueError('No se reconocieron tarjetas del catálogo')
        fingerprint = tuple(r['url'] for r in rows)
        if fingerprint in fingerprints and fingerprint:
            raise ValueError('La fuente repitió una página')
        fingerprints.add(fingerprint)
        before = len(result)
        for row in rows:
            if row['url'] not in seen:
                seen.add(row['url']); result.append(row)
        if pagination['has_next'] and len(result) == before:
            raise ValueError('Página siguiente sin nuevas tarjetas')
        if not pagination['has_next']:
            if not result:
                raise ValueError('El catálogo está vacío; se conserva la versión anterior')
            return {'version': 1, 'tipo': kind, 'items': result}
        pause(0.25)
    raise ValueError('El catálogo excedió el límite de páginas')


def write_catalogs(folder, fetch=fetch_json, pause=time.sleep):
    # Ambos catálogos se descargan y validan antes de modificar archivos existentes.
    documents = {name: collect(kind, fetch, pause) for kind, name in KINDS.items()}
    folder = pathlib.Path(folder); folder.mkdir(parents=True, exist_ok=True)
    temporary = []
    try:
        for name, doc in documents.items():
            text = json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
            with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=folder, delete=False) as f:
                temporary.append((pathlib.Path(f.name), folder / name)); f.write(text)
        for tmp, dest in temporary:
            os.replace(tmp, dest)
    finally:
        for tmp, _ in temporary:
            tmp.unlink(missing_ok=True)
    return {name: len(doc['items']) for name, doc in documents.items()}


if __name__ == '__main__':
    counts = write_catalogs(pathlib.Path(__file__).resolve().parent / 'catalogos')
    for name, count in counts.items():
        print(f'{name}: {count} títulos')
