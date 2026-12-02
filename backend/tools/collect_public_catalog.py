"""Read published collection-page product data for the local demo catalog.
Uses ordinary public HTML and its embedded JSON. No private endpoints, login,
challenge bypass or generated product records. Source stock is not synchronized.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
from threading import Lock
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from import_brand_catalog import CACHE, normalize

HOST_LOCKS = defaultdict(Lock)
LAST_REQUEST = {}
GLOBAL_SEEN = set()
SEEN_LOCK = Lock()
TARGET = 10300
JOBS = [
    ('jockey-hankies','Jockey','https://www.jockey.in','handkerchief','Men',2),
    ('jockey-inner','Jockey','https://www.jockey.in','underwear-for-men','Men',5),
    ('jockey-vests','Jockey','https://www.jockey.in','vests-for-men','Men',3),
    ('jockey-bras','Jockey','https://www.jockey.in','women-bras','Women',3),
    ('jockey-panties','Jockey','https://www.jockey.in','panties','Women',3),
    ('jockey-socks','Jockey','https://www.jockey.in','socks','Men',2),
    ('uspa-men','U.S. Polo Assn.','https://uspoloassn.in','shop-all-men','Men',400),
    ('uspa-women','U.S. Polo Assn.','https://uspoloassn.in','womenswear-shop-all','Women',100),
    ('uspa-kids','U.S. Polo Assn.','https://uspoloassn.in','all-kidswear','Kids',150),
    ('only','ONLY','https://www.only.in','all','Women',60),
    ('libas','Libas','https://www.libas.in','all','Women',115),
    ('jackjones','JACK & JONES','https://www.jackjones.in','all','Men',100),
    ('veromoda','VERO MODA','https://www.veromoda.in','all','Women',100),
]
VOID = {'img','br','hr','input','meta','link','source','wbr','area','base','embed','param','track','col'}


class CardAssets(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.current = None
        self.images = defaultdict(list)
        self.prices = {}
        self.capture = None
        self.depth = 0
    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag not in VOID:
            self.depth += 1
        handle = attrs.get('data-product-handle')
        href = attrs.get('href','')
        match = re.search(r'/products/([\w-]+)',href)
        if handle or match:
            self.current = handle or match.group(1)
        classes = attrs.get('class','')
        if self.current and ('price--original' in classes or 'price-item--regular' in classes):
            self.capture = [self.depth, self.current, []]
        if tag != 'img' or not self.current:
            return
        values = [attrs.get('data-src',''), attrs.get('src','')]
        for key in ['srcset','data-srcset']:
            if attrs.get(key):
                values.append(attrs[key].split(',')[-1].strip().split(' ')[0])
        for value in values:
            value = unescape(value or '').replace('{width}','720').strip()
            if value.startswith('//'):
                value = 'https:' + value
            if not value.startswith('https://') or any(word in value.lower() for word in ['.svg','transparent','loading','placeholder','data:image']):
                continue
            if value not in self.images[self.current]:
                self.images[self.current].append(value)
    def handle_data(self,data):
        if self.capture:
            self.capture[2].append(data)
    def handle_endtag(self,tag):
        if self.capture and self.depth == self.capture[0]:
            text = ''.join(self.capture[2]).replace(',','')
            price = re.search(r'\d+(?:\.\d+)?',text)
            if price:
                self.prices[self.capture[1]] = price.group(0)
            self.capture = None
        if tag not in VOID:
            self.depth = max(0,self.depth-1)


def parse_collection(raw, job):
    key,brand,base,collection,audience,_ = job
    if not re.search(r'(?:"currency"\s*:\s*"INR"|"active"\s*:\s*"INR"|"currencyCode"\s*:\s*"INR")',raw):
        raise ValueError('Cannot verify INR currency in public collection page')
    cards = CardAssets(); cards.feed(raw)
    decoder = json.JSONDecoder()
    meta = None
    for match in re.finditer(r'var meta\s*=\s*',raw):
        try:
            value,_ = decoder.raw_decode(raw[match.end():])
            if isinstance(value,dict) and isinstance(value.get('products'),list):
                meta=value;break
        except ValueError:
            continue
    metadata = {str(p['id']):p for p in (meta or {}).get('products',[]) if p.get('handle') and p.get('variants')}
    analytics = []
    for attrs,body in re.findall(r'<script([^>]*)>(.*?)</script>',raw,re.S):
        if 'webengage-product-analytics' in attrs:
            try:
                analytics.append(json.loads(body))
            except ValueError:
                pass
    output = {}
    if analytics:
        for entry in analytics:
            product = metadata.get(str(entry.get('shopify_product_id')))
            if not product:
                continue
            vs = [{'id':v['shopify_variant_id'],'title':str(v['size'])+' / '+str(v.get('color') or 'As pictured'),
                   'option1':str(v['size']),'option2':str(v.get('color') or 'As pictured'),
                   'sku':str(v.get('variant_id') or ''),'price':str(v['total_payable']),
                   'compare_at_price':str(v['mrp']),'available':bool(v.get('in_stock'))} for v in entry['variants']]
            image = entry.get('image_url','').strip()
            if image.startswith('//'):image='https:'+image
            if not image.startswith('https://'):continue
            output[product['id']] = {'id':product['id'],'handle':product['handle'],'title':entry['product_name'],'product_type':product.get('type',''),
                'tags':([audience] if collection != 'all' else []), 'options':[{'name':'Size','position':1},{'name':'Color','position':2}],
                'variants':vs,'images':[{'src':image}]+[{'src':i} for i in cards.images.get(product['handle'],[]) if i!=image][:1]}
    else:
        for product in metadata.values():
            handle=product['handle']; originals=product['variants']; images=cards.images.get(handle,[])
            if not images:continue
            title = originals[0]['name']
            suffix=' - '+str(originals[0].get('public_title') or '')
            if title.endswith(suffix):title=title[:-len(suffix)]
            vs=[]
            for variant in originals:
                option=str(variant.get('public_title') or 'One Size').split(' / ')
                price=Decimal(str(variant['price']))/100
                vs.append({'id':variant['id'],'title':str(variant.get('public_title') or 'One Size'),
                    'option1':option[0],'option2':' / '.join(option[1:]) or 'As pictured','sku':str(variant.get('sku') or ''),
                    'price':str(price),'compare_at_price':cards.prices.get(handle,str(price)), 'available':True})
            output[product['id']]={'id':product['id'],'handle':handle,'title':title,'product_type':product.get('type',''),
                'tags':([audience] if collection != 'all' else []), 'options':[{'name':'Size','position':1},{'name':'Color','position':2}],
                'variants':vs,'images':[{'src':i} for i in images[:2]],'source_stock_unknown':True}
    return list(output.values())


def fetch_page(job,page):
    key,_,base,collection,_,_ = job
    folder=CACHE/'public-pages';folder.mkdir(parents=True,exist_ok=True)
    cache=folder/f'{key}-{page:04d}.json'
    if cache.exists():
        data=json.loads(cache.read_text(encoding='utf-8'))
        if collection=='all':
            for product in data['products']:product['tags']=[]
        return data
    host=urlsplit(base).hostname
    with HOST_LOCKS[host]:
        delay=(1.5 if host=='uspoloassn.in' else 5.0)-(time.monotonic()-LAST_REQUEST.get(host,0))
        if delay>0:time.sleep(delay)
        LAST_REQUEST[host]=time.monotonic()
        url=base+'/collections/'+collection+'?page='+str(page)
        with urlopen(Request(url,headers={'User-Agent':'ClothifyDemoCatalog/1.0'}),timeout=30) as response:
            raw=response.read(6_000_001)
        if len(raw)>6_000_000:raise ValueError('Page exceeded size limit')
        products=parse_collection(raw.decode('utf-8'),job)
        data={'products':products,'fetched_at':datetime.now(timezone.utc).isoformat()}
        cache.write_text(json.dumps(data),encoding='utf-8')
        return data


def run(job):
    key,brand,base,collection,audience,max_pages=job
    found={};failures=[];previous=None
    try:
        for page in range(1,max_pages+1):
            if len(GLOBAL_SEEN)>=TARGET:break
            data=fetch_page(job,page)
            rows=data['products'];ids={p['id'] for p in rows}
            if not rows or ids==previous:break
            previous=ids
            for product in rows:
                row=normalize((key,brand,base,None,audience),product,data['fetched_at'])
                if row:
                    found[row['source_key']]={'product':product,'checked':data['fetched_at']}
                    with SEEN_LOCK:GLOBAL_SEEN.add(row['source_key'])
            (CACHE/(key+'-progress.json')).write_text(json.dumps({'entries':list(found.values())}),encoding='utf-8')
            print(f'{key}: page {page}, {len(found)} eligible styles; global {len(GLOBAL_SEEN)}',flush=True)
    except Exception as exc:
        failures.append({'source':key,'error':str(exc)})
    return job,found,failures


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--only-prefix',default='')
    args=parser.parse_args()
    jobs=[job for job in JOBS if job[0].startswith(args.only_prefix)]
    CACHE.mkdir(parents=True,exist_ok=True)
    aggregates=defaultdict(dict);failures=[]
    from import_brand_catalog import STORES, fetch_feed
    for store in STORES:
        try:
            _,products,checked=fetch_feed(store,True)
            for product in products:
                row=normalize(store,product,checked)
                if row:GLOBAL_SEEN.add(row['source_key'])
        except Exception:pass
    with ThreadPoolExecutor(max_workers=7) as pool:
        futures=[pool.submit(run,job) for job in jobs]
        for future in futures:
            job,found,errors=future.result();failures.extend(errors)
            basekey={'Jockey':'jockey','U.S. Polo Assn.':'uspa'}.get(job[1],job[0])
            aggregates[basekey].update(found)
            path=CACHE/(basekey+'-public.json')
            path.write_text(json.dumps({'entries':list(aggregates[basekey].values())}),encoding='utf-8')
    report={'eligible_products':sum(len(rows) for rows in aggregates.values()),'brands':{key:len(rows) for key,rows in aggregates.items()},'failures':failures}
    (CACHE/'public-discovery-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2),flush=True)


if __name__=='__main__':main()
