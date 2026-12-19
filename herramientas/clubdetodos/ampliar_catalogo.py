#!/usr/bin/env python3
"""Descubrimiento incremental de menús públicos; no descarga vídeos ni sesiones."""
from __future__ import annotations
import argparse, collections, datetime, json, os, re, tempfile, time, urllib.parse
from pathlib import Path
from generar_catalogo import fetch, parse_posters, safe_page, public_items

def looks_like_menu(url):
    u=safe_page(url)
    if not u:return False
    slug=urllib.parse.urlsplit(u).path.strip('/').lower()
    return (slug.startswith('lista-') or slug.startswith('menu-')) and not any(x in slug for x in ('-capitulo-', '-episodio-'))

def is_episode(url):
    path=urllib.parse.urlsplit(url).path.lower()
    return bool(re.search(r'-(?:capitulo|episodio)-?\d+(?:-|/|$)',path))

def save_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.club-indice-',suffix='.tmp')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,separators=(',',':'))
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def expand(catalog,state,fetcher=fetch,budget=40):
    if catalog.get('version')!=1 or not isinstance(catalog.get('secciones'),list):raise ValueError('Catálogo inválido')
    cached=state.get('paginas',{}) if state.get('version')==1 else {}
    if not isinstance(cached,dict):cached={}
    # Las copias previas también deben respetar la lista de páginas públicas.
    cached={key:{**entry,'items':public_items(entry['items'])} for key,entry in cached.items()
            if isinstance(key,str) and '|' in key and key.partition('|')[2] and safe_page(key.partition('|')[2]) and
            isinstance(entry,dict) and isinstance(entry.get('items'),list)}
    queue=collections.deque();seen=set();processed=0;failures=0;pending=set()
    sections={s['id']:s for s in catalog['secciones'] if isinstance(s,dict) and s.get('id')}
    for section in sections.values():section['items']=public_items(section.get('items',[]))
    for sid,section in sections.items():
        for item in section.get('items',[]):
            url=item.get('url','') if isinstance(item,dict) else ''
            if looks_like_menu(url):queue.append((sid,safe_page(url)))
    while queue:
        sid,url=queue.popleft();key=sid+'|'+str(url)
        if key in seen or not url:continue
        seen.add(key)
        entry=cached.get(key)
        valid=isinstance(entry,dict) and isinstance(entry.get('items'),list)
        stale=not valid or time.time()-float(entry.get('revisada',0))>7*86400
        if stale:
            if processed>=budget:
                pending.add(key)
                if not valid:continue
            else:
                processed+=1
                try:
                    children=parse_posters(fetcher(url))
                    if fetcher is fetch:time.sleep(.2)
                    if not children:raise ValueError('sin fichas reconocibles')
                    entry={'items':children,'revisada':time.time()};cached[key]=entry
                except (OSError,ValueError) as e:
                    failures+=1;pending.add(key);print('No se pudo leer un menú:',type(e).__name__,flush=True)
                    if not valid:continue
        children=entry['items'];section=sections[sid];existing={x.get('url') for x in section.get('items',[]) if isinstance(x,dict)}
        for item in children:
            if not isinstance(item,dict):continue
            child=safe_page(item.get('url',''))
            if not child:continue
            # Los capítulos se consultan al abrir la serie, no como tarjetas de portada.
            if is_episode(child):continue
            if child not in existing:
                section['items'].append(item);existing.add(child)
            if looks_like_menu(child):queue.append((sid,child))
    catalog['exploracion']={'estado':'en_progreso' if pending else 'menus_descubiertos','pendientes':len(pending),'consultadas_en_esta_ejecucion':processed,'fallidas_en_esta_ejecucion':failures,'aviso':'El recorrido de menús no garantiza incluir páginas huérfanas del sitio.'}
    catalog['actualizado_exploracion']=datetime.datetime.now(datetime.timezone.utc).isoformat()
    return catalog,{'version':1,'paginas':cached}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--catalogo',type=Path,default=Path('clubdetodos/catalogo.json'));ap.add_argument('--estado',type=Path,default=Path('clubdetodos/indice.json'));ap.add_argument('--limite',type=int,default=40);args=ap.parse_args()
    if args.limite<1 or args.limite>80:raise SystemExit('Límite inválido')
    catalog=json.loads(args.catalogo.read_text(encoding='utf-8'));state=json.loads(args.estado.read_text(encoding='utf-8')) if args.estado.exists() else {}
    catalog,state=expand(catalog,state,budget=args.limite)
    save_json(args.estado,state);save_json(args.catalogo,catalog)
    print('Exploración:',catalog['exploracion'],flush=True)
if __name__=='__main__':main()
