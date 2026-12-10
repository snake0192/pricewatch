import re, unicodedata, os, sqlite3, threading, time, json, decimal, urllib.parse, urllib.request, urllib.robotparser, ipaddress, socket
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from urllib.error import HTTPError, URLError
from flask import Flask, request, redirect, render_template_string, abort
from bs4 import BeautifulSoup
app=Flask(__name__)
DB=os.getenv('DB','/data/prices.db'); interval=int(os.getenv('INTERVAL_HOURS','6'))*3600
lock=threading.Lock(); wake=threading.Event()
def db():
 c=sqlite3.connect(DB,timeout=30); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
CATALOG = {
 'garmin vivoactive 6': [
 ('https://www.cyberport.de/smartphone-und-foto/wearables/garmin/pdp/q512-097/garmin-vivoactive-6-schwarz-schiefergrau-aluminium.html', 0),
 ('https://www.conrad.de/de/p/garmin-vivoactive-6-smartwatch-schwarz-grau-3413014.html', 0),
 ]}
def normalized(name):
 return ' '.join(re.findall(r'[a-z0-9]+', unicodedata.normalize('NFKD',name).encode('ascii','ignore').decode().lower()))
def discover(c, product, name):
 for url, shipping in CATALOG.get(normalized(name), []):
  c.execute('INSERT INTO sources(product,url,shipping) SELECT ?,?,? WHERE NOT EXISTS (SELECT 1 FROM sources WHERE product=? AND url=?)',(product,url,shipping,product,url))
def migrate(c):
 if not c.execute("SELECT 1 FROM settings WHERE key='catalog_11'").fetchone():
  for p in c.execute('SELECT * FROM products').fetchall(): discover(c,p['id'],p['name'])
  c.execute("INSERT INTO settings VALUES ('catalog_11','1')")
def init():
 with db() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,name TEXT NOT NULL,target INTEGER); CREATE TABLE IF NOT EXISTS sources(id INTEGER PRIMARY KEY,product INTEGER REFERENCES products(id) ON DELETE CASCADE,url TEXT NOT NULL,shipping INTEGER NOT NULL DEFAULT 0); CREATE TABLE IF NOT EXISTS checks(id INTEGER PRIMARY KEY,source INTEGER REFERENCES sources(id) ON DELETE CASCADE,stamp TEXT NOT NULL,price INTEGER,error TEXT); CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);''')
  if not c.execute("SELECT 1 FROM settings WHERE key='seed'").fetchone():
   c.execute('INSERT INTO products(name) VALUES (?)',('Garmin vívoactive 6',)); c.execute("INSERT INTO settings VALUES ('seed','1')")
  migrate(c)
def cents(v):
 d=decimal.Decimal(str(v).replace(',','.')); assert d.is_finite() and 0<=d<=1000000; return int((d*100).quantize(decimal.Decimal('1')))
def validate(url):
 p=urllib.parse.urlsplit(url)
 if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443): raise ValueError('Nur öffentliche HTTPS-URLs erlaubt')
 if any(not ipaddress.ip_address(x[4][0]).is_global for x in socket.getaddrinfo(p.hostname,443)): raise ValueError('Private Adresse verboten')
 return p
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**kw): return None
def fetch(url):
 validate(url); opener=urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({})); req=urllib.request.Request(url,headers={'User-Agent':'PriceWatch/1.2','Accept':'text/html,text/plain'})
 with opener.open(req,timeout=20) as r:
  data=r.read(4000001)
  if len(data)>4000000: raise ValueError('Antwort zu groß')
  return data.decode(r.headers.get_content_charset() or 'utf-8',errors='replace')
def walk(x):
 if isinstance(x,dict):
  yield x
  for v in x.values(): yield from walk(v)
 elif isinstance(x,list):
  for v in x: yield from walk(v)
def extract(html):
 prices=[]
 for s in BeautifulSoup(html,'html.parser').select('script[type="application/ld+json"]'):
  try: data=json.loads(s.get_text())
  except ValueError: continue
  for obj in walk(data):
   if 'Product' not in ([obj.get('@type')] if isinstance(obj.get('@type'),str) else (obj.get('@type') or [])): continue
   for offer in walk(obj.get('offers',[])):
    if offer.get('@type')!='Offer' or offer.get('priceCurrency')!='EUR': continue
    if str(offer.get('availability','')).split('/')[-1] not in ('InStock','LimitedAvailability','OnlineOnly'): continue
    if str(offer.get('itemCondition','NewCondition')).split('/')[-1]!='NewCondition': continue
    try:
     p=cents(offer['price']);
     if p>0: prices.append(p)
    except (ValueError,KeyError,AssertionError,decimal.InvalidOperation): pass
 if not prices: raise ValueError('Kein eindeutiges verfügbares EUR-Angebot gefunden')
 if len(set(prices))!=1: raise ValueError('Mehrere Preise/Varianten – eindeutige Produktseite nötig')
 return prices[0]
def browser_fetch(url):
 # Browser is opt-in per trusted origin; never retry a denied HTTP request.
 from playwright.sync_api import sync_playwright
 origin=validate(url).netloc
 allowed={x.strip().lower() for x in os.getenv('BROWSER_HOSTS','').split(',') if x.strip()}
 if origin.lower() not in allowed: raise ValueError('Browser für diese Domain nicht freigegeben (BROWSER_HOSTS)')
 with sync_playwright() as pw:
  browser=pw.chromium.launch(headless=True,chromium_sandbox=True)
  try:
   context=browser.new_context(user_agent='PriceWatch/1.2',service_workers='block',accept_downloads=False)
   def route(r):
    try:
     p=validate(r.request.url)
     if p.netloc!=origin or r.request.redirected_from or r.request.resource_type not in ('document','script','xhr','fetch','stylesheet'): return r.abort()
     r.continue_()
    except Exception: r.abort()
   context.route('**/*',route)
   page=context.new_page()
   response=page.goto(url,wait_until='domcontentloaded',timeout=20000)
   if not response or response.status>=400: raise ValueError('Browser: Zugriff verweigert oder HTTP-Fehler')
   page.wait_for_timeout(2500)
   html=page.content()
   if len(html)>4000000: raise ValueError('Browser-Antwort zu groß')
   return html
  finally: browser.close()
def price_for(url):
 p=validate(url); robots=urllib.robotparser.RobotFileParser()
 try: robots.parse(fetch('https://'+p.netloc+'/robots.txt').splitlines())
 except HTTPError as e:
  if e.code not in (404,410): raise
  robots.parse([])
 if not robots.can_fetch('PriceWatch',url): raise ValueError('robots.txt untersagt Abfrage')
 html=fetch(url)
 try: return extract(html)
 except ValueError as e:
  if str(e)!='Kein eindeutiges verfügbares EUR-Angebot gefunden': raise
  return extract(browser_fetch(url))
def friendly_error(e):
 if isinstance(e,HTTPError):
  if e.code in (401,403): return f'HTTP {e.code}: Zugriff verweigert. Andere zugelassene Preisquelle verwenden.'
  if e.code==429: return 'HTTP 429: Zu viele Anfragen. Nächste reguläre Prüfung abwarten.'
  return f'HTTP {e.code}: Quelle derzeit nicht abrufbar.'
 if isinstance(e,(TimeoutError,URLError)): return 'Netzwerkfehler oder Zeitüberschreitung: '+str(e)[:180]
 return str(e)[:300]
@app.template_filter('localtime')
def localtime(value):
 try: return datetime.fromisoformat(value).astimezone(ZoneInfo('Europe/Berlin')).strftime('%d.%m.%Y %H:%M:%S %Z')
 except (ValueError,TypeError): return value
def check(s):
 try:
  price=price_for(s['url'])+s['shipping']; error=None
 except Exception as e: price=None; error=friendly_error(e)
 with db() as c:
  if c.execute('SELECT 1 FROM sources WHERE id=?',(s['id'],)).fetchone(): c.execute('INSERT INTO checks(source,stamp,price,error) VALUES (?,?,?,?)',(s['id'],datetime.now(timezone.utc).isoformat(timespec='seconds'),price,error))
def worker():
 while True:
  wake.clear()
  with lock:
   with db() as c: sources=c.execute('SELECT * FROM sources').fetchall()
   for s in sources: check(s); time.sleep(2)
  wake.wait(interval)
@app.post('/action')
def action():
 # Reject cross-origin browser submissions; intended for trusted local access only.
 origin=request.headers.get('Origin');
 if origin and urllib.parse.urlsplit(origin).netloc!=request.host: abort(403)
 f=request.form; a=f.get('action');
 try:
  with db() as c:
   if a=='add':
    name=f['name'][:200]; cur=c.execute('INSERT INTO products(name,target) VALUES (?,?)',(name,cents(f['target']) if f.get('target') else None)); discover(c,cur.lastrowid,name)
   elif a=='discover':
    p=c.execute('SELECT * FROM products WHERE id=?',(int(f['id']),)).fetchone()
    if p: discover(c,p['id'],p['name'])
   elif a=='target': c.execute('UPDATE products SET target=? WHERE id=?',(cents(f['target']) if f.get('target') else None,int(f['id'])))
   elif a=='source':
    validate(f['url']); c.execute('INSERT INTO sources(product,url,shipping) VALUES (?,?,?)',(int(f['id']),f['url'],cents(f['shipping'])))
   elif a=='delete': c.execute('DELETE FROM products WHERE id=?',(int(f['id']),))
   elif a=='remove': c.execute('DELETE FROM sources WHERE id=?',(int(f['id']),))
   elif a!='check': abort(400)
 except (ValueError,AssertionError,decimal.InvalidOperation,sqlite3.Error,OSError) as e: return 'Ungültige Eingabe: '+str(e),400
 if a in ('source','check','add','discover'): wake.set()
 return redirect('/')
@app.get('/')
def home():
 with db() as c:
  products=[]
  for p in c.execute('SELECT * FROM products').fetchall():
   d=dict(p); d['sources']=[]
   for s in c.execute('SELECT * FROM sources WHERE product=?',(p['id'],)).fetchall():
    q=dict(s); q['history']=c.execute('SELECT * FROM checks WHERE source=? ORDER BY id DESC LIMIT 100',(s['id'],)).fetchall(); q['last']=q['history'][0] if q['history'] else None; q['last_ok']=c.execute('SELECT * FROM checks WHERE source=? AND price IS NOT NULL ORDER BY id DESC LIMIT 1',(s['id'],)).fetchone(); d['sources'].append(q)
   valid=[s['last']['price'] for s in d['sources'] if s['last'] and s['last']['price'] is not None]; d['best']=min(valid) if valid else None; products.append(d)
 return render_template_string(TEMPLATE,products=products,interval=interval//3600)
@app.template_filter('eur')
def eur(v): return '–' if v is None else f'{v/100:.2f}'.replace('.',',')+' €'
TEMPLATE='''<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>PriceWatch</title><style>body{font:16px system-ui;background:#eef2f6;color:#17283b;max-width:1000px;margin:32px auto;padding:0 16px}article,header{background:white;padding:24px;border-radius:14px;margin:16px 0}input,button{font:inherit;padding:9px;margin:4px;border:1px solid #aab8c5;border-radius:6px}button{background:#164e78;color:white;cursor:pointer}form{display:flex;flex-wrap:wrap;align-items:center}a{overflow-wrap:anywhere}table{width:100%;text-align:left}td,th{padding:6px;border-bottom:1px solid #ddd}.alarm{color:#087344;font-weight:bold}.error{color:#a32b20}svg{width:100%;height:100px}</style><header><h1>PriceWatch 1.2</h1><p>Automatische Prüfung alle {{interval}} Stunden · Preise inkl. eingetragener Versandkosten · vorausgefüllter Versand 0 € bitte prüfen</p><form method="post" action="/action"><button name="action" value="check">Jetzt prüfen</button></form><form method="post" action="/action"><input name="name" placeholder="Artikelname" required><input name="target" type="number" min="0" step="0.01" placeholder="Wunschpreis"><button name="action" value="add">Artikel hinzufügen</button></form></header>{% for p in products %}<article><h2>{{p.name}}</h2><h1>{{p.best|eur}}</h1>{% if p.best is not none and p.target is not none and p.best <= p.target %}<p class="alarm">Wunschpreis erreicht!</p>{% endif %}<form method="post" action="/action"><input type="hidden" name="id" value="{{p.id}}"><label>Wunschpreis <input name="target" type="number" min="0" step="0.01" value="{{p.target/100 if p.target is not none else ''}}"></label><button name="action" value="target">Speichern</button></form><form method="post" action="/action"><input type="hidden" name="id" value="{{p.id}}"><input name="url" type="url" placeholder="HTTPS-Produktseite" required><label>Versand € <input name="shipping" type="number" min="0" step="0.01" value="0" required></label><button name="action" value="source">Shop hinzufügen</button></form><form method="post" action="/action"><input type="hidden" name="id" value="{{p.id}}"><button name="action" value="discover">Bekannte Shops hinzufügen</button></form><p>Weitere Händler: <a href="https://www.google.com/search?q={{(p.name ~ ' kaufen Deutschland')|urlencode}}" target="_blank" rel="noopener noreferrer">Websuche öffnen</a> · <a href="https://www.idealo.de/preisvergleich/MainSearchProductCategory.html?q={{p.name|urlencode}}" target="_blank" rel="noopener noreferrer">Idealo</a> · <a href="https://geizhals.de/?fs={{p.name|urlencode}}" target="_blank" rel="noopener noreferrer">Geizhals</a></p>{% if not p.sources %}<p>Noch keine Quellen. Bitte konkrete Produktseiten hinzufügen.</p>{% endif %}{% for s in p.sources %}<hr><a href="{{s.url}}" rel="noreferrer">{{s.url}}</a><p>{{s.last.price|eur if s.last else 'Noch nicht geprüft'}} · {{s.last.stamp|localtime if s.last else ''}}</p>{% if s.last_ok %}<p>Letzter erfolgreicher Preis: {{s.last_ok.price|eur}} · {{s.last_ok.stamp|localtime}}</p>{% endif %}{% if s.last and s.last.error %}<p class="error">{{s.last.error}}</p>{% endif %}{% set vals=s.history|rejectattr('price','none')|map(attribute='price')|list|reverse|list %}{% if vals|length > 1 %}<svg viewBox="0 0 600 100" preserveAspectRatio="none" role="img" aria-label="Preisverlauf"><polyline fill="none" stroke="#1672aa" stroke-width="2" points="{% for v in vals %}{{loop.index0*600/(vals|length-1)}},{{90-80*(v-vals|min)/([1,vals|max-vals|min]|max)}} {% endfor %}"/></svg>{% endif %}<details><summary>Preisverlauf (letzte 100 Prüfungen)</summary><table><tr><th>Zeit (Berlin)</th><th>Gesamtpreis</th><th>Status</th></tr>{% for h in s.history %}<tr><td>{{h.stamp|localtime}}</td><td>{{h.price|eur}}</td><td>{{h.error or 'OK'}}</td></tr>{% endfor %}</table></details><form method="post" action="/action"><input type="hidden" name="id" value="{{s.id}}"><button name="action" value="remove">Quelle löschen</button></form>{% endfor %}<form method="post" action="/action"><input type="hidden" name="id" value="{{p.id}}"><button name="action" value="delete">Artikel samt Verlauf löschen</button></form></article>{% endfor %}</html>'''
if __name__=='__main__':
 from waitress import serve
 init(); threading.Thread(target=worker,daemon=True).start(); serve(app,host='0.0.0.0',port=8080)
