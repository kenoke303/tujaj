#!/usr/bin/env python3
"""Catálogo de fichas públicas; no almacena vídeos ni credenciales."""
from __future__ import annotations
import argparse, datetime, json, os, re, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = 'https://www.clubvideostv.com/'
SECTIONS = [
 ('novelas','Novelas de Chile','lista-chile'),('novelas','Novelas de Colombia','lista-colombia'),
 ('novelas','Novelas mexicanas','lista-novelas-mexicanas'),('novelas','Novelas mexicanas retro','lista-novelas-mexicanas-retro'),
 ('series','Series Telemundo','lista-series-telemundo'),('series','Reality España','lista-series-spain'),
 ('series','Series mexicanas','lista-seriestv-mexicanas'),('series','Matrimonio con hijos','lista-matrimonio-con-hijos'),
 ('series','Alf','lista-alf-serie'),('series','Farscape','lista-farscape'),('series','Dragon Ball','lista-dragon-ball-super'),
 ('peliculas','Películas','menu-de-peliculas'),('peliculas','Planeta de los simios','lista-planeta-de-los-simios'),
 ('peliculas','Películas históricas','lista-serie-hitler'),
]

def safe_page(value):
    try:
        u=urllib.parse.urlsplit(urllib.parse.urljoin(ROOT,value));port=u.port
    except (TypeError,ValueError):return None
    if u.scheme!='https' or u.hostname!='www.clubvideostv.com' or u.username or u.password or u.query or u.fragment: return None
    if port not in (None,443) or not u.path.startswith('/') or '..' in u.path: return None
    return urllib.parse.urlunsplit(('https','www.clubvideostv.com',u.path.rstrip('/')+'/', '', ''))

def safe_image(value):
    if not value:return ''
    try:
        u=urllib.parse.urlsplit(urllib.parse.urljoin(ROOT,value));port=u.port
    except (TypeError,ValueError):return ''
    host=u.hostname or ''
    if u.scheme!='https' or u.username or u.password or port not in (None,443): return ''
    if host not in ('www.clubvideostv.com','clubvideostv.com','image.tmdb.org','i.imgur.com') and not host.endswith('.googleusercontent.com'):return ''
    return u.geturl()

def public_items(items):
    """Descarta enlaces fuera del sitio público, también de catálogos anteriores."""
    if not isinstance(items,list):return []
    return [item for item in items if isinstance(item,dict) and isinstance(item.get('url'),str)
            and item['url'].strip() and safe_page(item['url'])]

_VOID = {'img','br','meta','link','input','hr','source','embed','wbr','area','base','col','param','track'}

class _LinkParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.stack=[];self.anchor=None;self.items=[]
    def allowed_scope(self):raise NotImplementedError
    def make_item(self, anchor):raise NotImplementedError
    def handle_starttag(self,tag,attrs):
        d=dict(attrs);classes=set(d.get('class','').split())
        if tag not in _VOID:self.stack.append((tag,classes))
        if tag=='a' and d.get('href') and self.anchor is None and self.allowed_scope():
            self.anchor={'url':d['href'],'title':[],'alt':d.get('title',''),'image':''}
        if self.anchor and tag=='img':
            self.anchor['image']=d.get('data-src') or d.get('src') or ''
            self.anchor['alt']=self.anchor['alt'] or d.get('alt','')
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in _VOID:self.handle_endtag(tag)
    def handle_data(self,data):
        if self.anchor:self.anchor['title'].append(data)
    def handle_endtag(self,tag):
        if tag=='a' and self.anchor:
            item=self.make_item(self.anchor);self.anchor=None
            if item:self.items.append(item)
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:];break

class PosterParser(_LinkParser):
    def allowed_scope(self):return any('vk-poster' in c for _,c in self.stack)
    def make_item(self,a):
        url=safe_page(a['url']);title=' '.join(' '.join(a['title']).split()) or a['alt'].strip()
        if url and title and len(title)<=200:return {'titulo':title,'url':url,'imagen':safe_image(a['image'])}

class ContentLinkParser(_LinkParser):
    """Reconoce fichas del contenido, incluso listas textuales, sin ejecutar scripts."""
    def allowed_scope(self):return any('entry-content' in c or 'wp-block-post-content' in c for _,c in self.stack)
    def make_item(self,a):
        url=safe_page(a['url']);title=' '.join(' '.join(a['title']).split()) or a['alt'].strip();image=safe_image(a['image'])
        label=title.casefold()
        generic=('ver lista de capítulos completo','ver lista de capitulos completo','inicio','siguiente','anterior')
        useful=image or label.startswith(('ver ','capítulo ','capitulo ','episodio '))
        if url and useful and title and len(title)<=200 and label not in generic and not url.rstrip('/').endswith('/pronto'):
            return {'titulo':title,'url':url,'imagen':image}

def decoded_static_markup(document):
    """Solo decodifica texto URL del patrón estático de WordPress, sin evaluar scripts."""
    out=[]
    for raw in re.findall(r'document\.write\s*\(\s*unescape\s*\(\s*("(?:[^"\\]|\\.)*")\s*\)\s*\)',document):
        try:
            value=json.loads(raw)
            if len(value)<=500000:out.append(urllib.parse.unquote(value))
        except (ValueError,TypeError):pass
    return out

def parse_posters(document):
    p=PosterParser();p.feed(document)
    other=ContentLinkParser();other.feed(document)
    for markup in decoded_static_markup(document):
        other.feed('<div class="entry-content">'+markup+'</div>')
    seen=set();rows=[]
    for item in p.items+other.items:
        if item['url'] not in seen:rows.append(item);seen.add(item['url'])
    return rows

class SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not safe_page(newurl):raise urllib.error.HTTPError(newurl,code,'Redirección no permitida',headers,fp)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(path):
    url=safe_page(path)
    if not url:raise ValueError('URL no permitida')
    req=urllib.request.Request(url,headers={'User-Agent':'ClubDeTodos-Catalogo/1.0','Accept':'text/html'})
    with urllib.request.build_opener(SameHostRedirect()).open(req,timeout=12) as r:
        raw=r.read(2_500_001)
        if len(raw)>2_500_000:raise ValueError('Página demasiado grande')
        return raw.decode(r.headers.get_content_charset() or 'utf-8',errors='replace')

def run(dest,fixture=None):
    old={}
    if dest.exists():
        try:
            existing=json.loads(dest.read_text(encoding='utf-8'));old={s['id']:s for s in existing.get('secciones',[])}
            for section in old.values():section['items']=public_items(section.get('items',[]))
        except (OSError,ValueError,KeyError,TypeError):pass
    sections=[];ok=0;failed=[]
    for category,title,slug in SECTIONS:
        section={'id':slug,'categoria':category,'titulo':title,'url':safe_page(slug),'items':[],'estado':'sin_datos'}
        if fixture and slug!='lista-series-telemundo':
            section['items']=old.get(slug,{}).get('items',[])
            section['estado']='conservada' if section['items'] else 'sin_datos';failed.append(slug)
        else:
            try:
                content=fixture.read_text(encoding='utf-8') if fixture else fetch(slug)
                items=parse_posters(content)
                if not items:raise ValueError('Sin fichas reconocibles')
                if not fixture and slug=='menu-de-peliculas':
                    # Las sagas pueden contener películas adicionales dentro de su propia lista.
                    seen={item['url'] for item in items};expanded=[];nested_failed=False
                    nested=[item for item in items if urllib.parse.urlsplit(item['url']).path.strip('/').startswith('lista-')]
                    if len(nested)>20:nested_failed=True;failed.append(slug+':limite')
                    for item in nested[:20]:
                        try:
                            children=parse_posters(fetch(item['url']))
                            if not children:raise ValueError('Sin fichas reconocibles')
                            for child in children:
                                if child['url'] not in seen:expanded.append(child);seen.add(child['url'])
                        except (OSError,ValueError,urllib.error.URLError) as e:
                            nested_failed=True
                            failed.append(slug+':subseccion')
                            print(f'{title}: una subsección no pudo actualizarse ({type(e).__name__})',file=sys.stderr,flush=True)
                    if nested_failed:
                        for item in old.get(slug,{}).get('items',[]):
                            if item.get('url') not in seen:expanded.append(item);seen.add(item.get('url'))
                    items+=expanded
                section['items']=items;section['estado']='actualizada';ok+=1
                print(f'{title}: {len(items)} fichas',flush=True)
            except (OSError,ValueError,urllib.error.URLError) as e:
                section['items']=old.get(slug,{}).get('items',[])
                section['estado']='conservada' if section['items'] else 'sin_datos';failed.append(slug)
                print(f'{title}: no se pudo actualizar ({type(e).__name__}); se conserva lo anterior',file=sys.stderr,flush=True)
        sections.append(section)
        if not fixture:time.sleep(.25)
    if not ok:raise RuntimeError('Ninguna sección pudo actualizarse; se conserva el catálogo anterior')
    data={'version':1,'actualizado':datetime.datetime.now(datetime.timezone.utc).isoformat(),'alcance':'menu_principal','parcial':bool(failed),'secciones_sin_actualizar':list(dict.fromkeys(failed)),'secciones':sections}
    dest.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.clubdetodos-',suffix='.tmp',dir=dest.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,separators=(',',':'))
        os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return data

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--destino',type=Path,default=Path('clubdetodos/catalogo.json'));ap.add_argument('--fixture-telemundo',type=Path);args=ap.parse_args()
    try:run(args.destino,args.fixture_telemundo)
    except Exception as e:print(f'No se actualizó el catálogo: {type(e).__name__}: {e}',file=sys.stderr);sys.exit(1)
