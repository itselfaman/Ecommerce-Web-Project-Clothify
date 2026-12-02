"""Import product-specific size references from the brand's own product page.
Missing charts keep a source link rather than inventing measurements.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from collections import defaultdict, Counter
from threading import Lock
import json
import re
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_brand_catalog import download_image
ROOT = Path(__file__).resolve().parents[2]
LOCKS = defaultdict(Lock)


class Tables(HTMLParser):
    def __init__(self):
        super().__init__(); self.tables=[]; self.table=None; self.row=None; self.cell=None
    def handle_starttag(self, tag, attrs):
        if tag == 'table': self.table=[]
        if self.table is not None and tag == 'tr': self.row=[]
        if self.row is not None and tag in {'td','th'}: self.cell=[]
    def handle_endtag(self, tag):
        if tag in {'td','th'} and self.cell is not None:
            self.row.append(' '.join(''.join(self.cell).split())); self.cell=None
        if tag == 'tr' and self.row is not None:
            if self.row: self.table.append(self.row)
            self.row=None
        if tag == 'table' and self.table is not None:
            self.tables.append(self.table);self.table=None
    def handle_data(self,data):
        if self.cell is not None: self.cell.append(data)


def normalized(table):
    if len(table)<2:return []
    headers=[h.lower() for h in table[0]]
    result=[]
    if headers[0] in {'size','top size','bottom size'} and not any('chest' in h or 'waist' in h for h in headers):
        for column,label in enumerate(table[0][1:],1):
            row={'size':label,'chest':'','waist':'','hips':'','length':''}
            for values in table[1:]:
                if len(values)<=column:continue
                key=values[0].lower()
                target='chest' if key in {'bust','chest'} else 'waist' if 'waist' in key else 'hips' if key in {'hip','hips','seat'} else 'length' if 'front length' in key or 'outseam' in key else None
                if target:row[target]=values[column]
            if any(row[k] for k in ['chest','waist','hips','length']):result.append(row)
    else:
        size_index=next((i for i,h in enumerate(headers) if h=='size'),0)
        for values in table[1:]:
            if len(values)<=size_index:continue
            row={'size':values[size_index],'chest':'','waist':'','hips':'','length':''}
            for index,h in enumerate(headers):
                target='chest' if 'chest' in h or 'bust' in h else 'waist' if 'waist' in h else 'hips' if 'hip' in h else 'length' if h=='length' else None
                if target and index<len(values):row[target]=values[index]
            if any(row[k] for k in ['chest','waist','hips','length']):result.append(row)
    return result[:30]


def enrich(p):
    path=ROOT/'.tools'/'catalog'/('size-'+str(p['source_key'].split(':')[-1])+'.html')
    try:
        if path.exists(): body=path.read_text(encoding='utf-8')
        else:
            with LOCKS[urlsplit(p['source_url']).hostname]:
                time.sleep(1.5)
                with urlopen(Request(p['source_url'],headers={'User-Agent':'ClothifyDemoCatalog/1.0'}),timeout=15) as r:
                    body=r.read(4_000_000).decode('utf-8')
            path.write_text(body,encoding='utf-8')
        parser=Tables();parser.feed(body)
        guide={'unit':'in' if p['brand'] in {"Levi's",'Libas'} else 'cm','measurement_type':'garment',
            'source_url':p['source_url'],'rows':[], 'note':'Retailer reference for this style. Fits can vary; compare the exact product chart before choosing.',
            'checked_at':datetime.now(timezone.utc).isoformat()}
        sizes={v['size'].split(' / ')[0].lower() for v in p['variant_data']}
        for table in parser.tables:
            rows=normalized(table)
            if rows and any(r['size'].lower() in sizes for r in rows):
                guide['rows']=rows
                break
        if p['brand']=='ONLY' and p['category'] in {'Tops','T-Shirts','Shirts'} and not guide['rows']:
            guide.update(unit='cm',measurement_type='body',source_url='https://www.only.in/pages/size-chart-tops-t-shirts-shirts',
                rows=[{'size':size,'chest':str(bust),'waist':'','hips':'','length':''} for size,bust in [('XXS',75),('XS',80),('S',85),('M',90),('L',95),('XL',100),('XXL',105)]])
        if p['brand']=='Gini & Jony':
            match=re.search(r'class="halo-size-chart[^>]*>(.*?)</div>',body,re.S)
            image=re.search(r'src="([^"]+)"',match[1]) if match else None
            if image:
                url=unescape(image[1]);url='https:'+url if url.startswith('//') else url
                guide['image']=download_image(url)
        if not guide['rows'] and not guide.get('image'):
            guide['note']='Exact measurements are provided in this style\'s size guide on the brand website. No unverified measurements have been filled in.'
        p['size_guide']=guide
        return 'table' if guide['rows'] else 'image' if guide.get('image') else 'source_link'
    except Exception:
        p['size_guide']={'unit':'cm','measurement_type':'body','rows':[], 'source_url':p['source_url'],
            'note':'Open the brand product page for its exact size chart. The chart could not be imported.'}
        return 'source_link'


def main():
    path=ROOT/'backend'/'brand-catalog.json'
    data=json.loads(path.read_text(encoding='utf-8'))
    with ThreadPoolExecutor(max_workers=8) as pool:counts=Counter(pool.map(enrich,data))
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'products':len(data),'size_guides':dict(counts)}))


if __name__=='__main__':main()
