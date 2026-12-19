#!/usr/bin/env python3
"""Verifica una única fuente pública aportada como ejemplo, sin reproducir contenido."""
import re, sys, urllib.error, urllib.parse, urllib.request
ALLOWED={'www.clubvideostv.com','new.clubvideostv.com','cdn.streamcash.to'}
class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        p=urllib.parse.urlsplit(newurl)
        if p.scheme!='https' or p.hostname not in ALLOWED or p.username or p.password or p.port not in (None,443):
            raise urllib.error.HTTPError(newurl,code,'Destino no permitido',headers,fp)
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def fetch(url,limit):
    u=urllib.parse.urlsplit(url)
    if u.scheme!='https' or u.hostname not in ALLOWED or u.username or u.password or u.port not in (None,443):raise ValueError('Destino no permitido')
    req=urllib.request.Request(url,headers={'User-Agent':'ClubDeTodos-Diagnostico/1.0'})
    with urllib.request.build_opener(Redirect()).open(req,timeout=12) as response:
        return response.status,response.read(limit).decode('utf-8',errors='replace')
try:
    ep='https://www.clubvideostv.com/sin-senos-si-hay-paraiso-temporada-4-capitulo-1/'
    _,first=fetch(ep,2_500_000)
    match=re.search(r'''link\.href\s*=\s*['"](https://new\.clubvideostv\.com/[A-Za-z0-9-]+/?)['"]''',first)
    if not match:raise ValueError('No se encontró enlace de la página del episodio')
    _,second=fetch(match.group(1),2_500_000)
    option=re.search(r'''https://okvk\.clubvideostv\.com/strcashto1\.php\?v=([A-Za-z0-9_-]{3,100})(?:['"&]|$)''',second)
    if not option:raise ValueError('No se encontró Play 1 compatible')
    ident=option.group(1)
    status,body=fetch('https://cdn.streamcash.to/videos/'+ident+'/index.m3u8',4096)
    if not body.lstrip('\ufeff\r\n \t').startswith('#EXTM3U'):raise ValueError('La respuesta no es un manifiesto HLS')
    print('Ejemplo: ficha OK; Play 1 reconocido; manifiesto HLS HTTP',status)
except (OSError,ValueError,urllib.error.URLError) as e:
    print('Ejemplo no verificado:',type(e).__name__,str(e).split(':')[0],file=sys.stderr)
    sys.exit(1)
