import json
import pathlib
import tempfile
import unittest
from urllib.parse import urlsplit, parse_qs
import generar_catalogos as g


def item(kind, slug, name):
    section = 'pelicula' if kind == 'movie' else 'serie'
    return {'kind': kind, 'title': name, 'url': f'/{section}/{slug}', 'poster_path': '/poster.jpg', 'year': 2020, 'vote_average': 7.5}


def sample(url):
    q = parse_qs(urlsplit(url).query); k=q['kind'][0]; page=int(q['page'][0])
    rows = [item(k, 'a', 'A'), item(k, 'b', 'B')] if page == 1 else [item(k, 'b', 'B'), item(k, 'c', 'C')]
    return {'kind': k, 'items': rows, 'pagination': {'page': page, 'has_next': page == 1}}


class Tests(unittest.TestCase):
    def test_pages_are_deduplicated_and_separated(self):
        for kind in g.KINDS:
            doc=g.collect(kind,sample,lambda _:None)
            self.assertEqual([x['titulo'] for x in doc['items']], ['A','B','C'])
            self.assertEqual(doc['tipo'],kind)
            self.assertTrue(all(x['url'].startswith('https://pelisjuanita.org/') for x in doc['items']))
    def test_does_not_accept_foreign_urls_or_wrong_kind(self):
        self.assertIsNone(g.clean_item({'kind':'serie','title':'x','url':'https://attacker.example/serie/x'},'serie'))
        self.assertIsNone(g.clean_item(item('movie','a','x'),'serie'))
    def test_failed_second_catalog_keeps_existing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=pathlib.Path(tmp)/'peliculas.json'; b=pathlib.Path(tmp)/'series.json'
            a.write_text('antes-pelis'); b.write_text('antes-series')
            def failed(url):
                if parse_qs(urlsplit(url).query)['kind'][0]=='serie': raise OSError('falló')
                return sample(url)
            with self.assertRaises(OSError):g.write_catalogs(tmp,failed,lambda _:None)
            self.assertEqual(a.read_text(),'antes-pelis');self.assertEqual(b.read_text(),'antes-series')
    def test_repeated_page_is_rejected(self):
        def repeat(url):
            q=parse_qs(urlsplit(url).query);k=q['kind'][0];p=int(q['page'][0])
            return {'kind':k,'items':[item(k,'a','A')],'pagination':{'page':p,'has_next':True}}
        with self.assertRaisesRegex(ValueError,'repitió'):g.collect('movie',repeat,lambda _:None)
    def test_missing_pagination_fails(self):
        with self.assertRaises(ValueError):g.collect('movie',lambda _: {'kind':'movie','items':[]},lambda _:None)
    def test_output_contains_public_fields_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            g.write_catalogs(tmp,sample,lambda _:None)
            doc=json.loads((pathlib.Path(tmp)/'series.json').read_text())
            self.assertEqual(set(doc['items'][0]),{'titulo','url','imagen','anio','puntuacion'})
            self.assertEqual(doc['tipo'],'serie')

if __name__=='__main__': unittest.main()
