import json
from pathlib import Path
import tempfile
import unittest
import generar_catalogos as g


def page(kind, titles, total, next_page=None):
    prefix = '/pelicula/' if kind == 'movie' else '/serie/'
    rows = []
    for title in titles:
        rows.append(f'''<a class="cd" href="{prefix}{title}"><picture><img src="https://image.tmdb.org/t/p/w780/a.jpg" srcset="https://image.tmdb.org/t/p/w300/a.jpg 300w"></picture><span class="cd-t">{title}</span><span class="cd-m"><b class="match">80%</b><span>2026</span></span></a>''')
    nxt = f'<a rel="next" href="{next_page}">Siguiente</a>' if next_page else ''
    return f'<p class="lead">{total} títulos</p>' + ''.join(rows) + nxt


class CatalogTests(unittest.TestCase):
    def test_extracts_only_metadata_and_validates_origin(self):
        parser = g.Listing('movie'); parser.feed(page('movie', ['uno'], 1)); parser.close()
        self.assertEqual(1, parser.declared_total())
        self.assertEqual({'titulo', 'url', 'imagen', 'anio', 'puntuacion'}, set(parser.rows[0]))
        self.assertEqual(8, parser.rows[0]['puntuacion'])
        self.assertFalse(g.url_allowed('https://modocineplus.com.evil.test/pelicula/uno', 'movie'))
        self.assertFalse(g.url_allowed('https://modocineplus.com:bad/pelicula/uno', 'movie'))
        self.assertEqual('', g.picture('https://evil.test/a.jpg'))

    def test_follows_next_and_collects_all(self):
        pages = {g.BASE + '/peliculas': page('movie', ['uno', 'dos'], 3, '/peliculas/page/2'),
                 g.BASE + '/peliculas/page/2': page('movie', ['tres'], 3)}
        result = g.collect('movie', full=True, fetch=pages.__getitem__, delay=0)
        self.assertEqual(['uno', 'dos', 'tres'], [row['titulo'] for row in result['items']])

    def test_rejects_incomplete_or_repeated_pagination(self):
        pages = {g.BASE + '/series': page('serie', ['uno'], 40, '/series/page/2'),
                 g.BASE + '/series/page/2': page('serie', ['uno'], 40, '/series/page/3')}
        with self.assertRaises(ValueError): g.collect('serie', full=True, fetch=pages.__getitem__, delay=0)
        with self.assertRaises(ValueError): g.collect('movie', full=True, fetch=lambda _: page('movie', ['uno'], 10), delay=0)

    def test_incremental_keeps_existing_older_entries(self):
        old = [dict(titulo='viejo', url=g.BASE + '/pelicula/viejo', imagen='', anio=2020, puntuacion=None)]
        data = g.collect('movie', previous=old, fetch=lambda _: page('movie', ['nuevo'], 1, '/peliculas/page/2'), delay=0, incremental_pages=1)
        self.assertEqual(['nuevo', 'viejo'], [row['titulo'] for row in data['items']])

    def test_old_entries_cannot_smuggle_additional_fields(self):
        with tempfile.TemporaryDirectory() as folder:
            data = {'version': 1, 'tipo': 'movie', 'items': [{'titulo': 'uno', 'url': g.BASE + '/pelicula/uno', 'imagen': '', 'anio': None, 'puntuacion': None, 'token': 'no publicar'}]}
            (Path(folder) / 'peliculas.json').write_text(json.dumps(data), encoding='utf-8')
            self.assertNotIn('token', g.existing_file(Path(folder), 'movie')[0])

    def test_failure_does_not_replace_existing_output(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder); (target / 'peliculas.json').write_text('original', encoding='utf-8')
            def fetch(url):
                if url.endswith('/peliculas'): return page('movie', ['uno'], 1)
                raise ValueError('serie no disponible')
            with self.assertRaises(ValueError): g.write_catalogs(target, target / 'old', True, fetch=fetch, delay=0)
            self.assertEqual('original', (target / 'peliculas.json').read_text(encoding='utf-8'))


if __name__ == '__main__': unittest.main()
