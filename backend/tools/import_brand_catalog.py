"""Import a bounded, source-attributed demo catalog from official India brand feeds.
Run from repo root: .venv/Scripts/python.exe backend/tools/import_brand_catalog.py
Re-run to refresh prices/assets; then rebuild Compose to load the snapshot.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
import argparse
import json
import re
import time
from threading import Lock
from collections import defaultdict
from urllib.error import HTTPError

HOST_LOCKS = defaultdict(Lock)
LAST_REQUEST = {}

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / '.tools' / 'catalog'
ASSETS = ROOT / 'public' / 'products' / 'brands'
STORES = [
    ('levis', "Levi's", 'https://levi.in', None, None),
    ('uspa', 'U.S. Polo Assn.', 'https://uspoloassn.in', None, None),
    ('only', 'ONLY', 'https://www.only.in', None, 'Women'),
    ('gini', 'Gini & Jony', 'https://giniandjony.com', None, 'Kids'),
    *[('libas-' + (handle.replace('@', '') if handle else 'all'), 'Libas', 'https://www.libas.in', handle, 'Women')
      for handle in [None, '@page2', '@page3', '3-piece-co-ord']],
]


def get_json(url):
    host = urlsplit(url).hostname
    with HOST_LOCKS[host]:
        for attempt in range(4):
            delay = 1.5 - (time.monotonic() - LAST_REQUEST.get(host, 0))
            if delay > 0: time.sleep(delay)
            LAST_REQUEST[host] = time.monotonic()
            try:
                with urlopen(Request(url, headers={'User-Agent': 'ClothifyDemoCatalog/1.0', 'Accept': 'application/json'}), timeout=30) as response:
                    return json.load(response)
            except HTTPError as error:
                if error.code != 429 or attempt == 3: raise
                retry_after = max(5, int(error.headers.get('Retry-After', 5)))
                if retry_after > 30: raise  # Keep the prior snapshot and retry later.
                time.sleep(retry_after)


def fetch_feed(store, cached):
    key, brand, base, collection, audience = store
    path = CACHE / (key + '.json')
    if cached and path.exists():
        return store, json.loads(path.read_text(encoding='utf-8'))['products'], datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
    page = collection[5:] if collection and collection.startswith('@page') else None
    route = f'/collections/{collection}/products.json' if collection and not page else '/products.json'
    data = get_json(base + route + '?limit=250' + ('&page=' + page if page else ''))
    path.write_text(json.dumps(data), encoding='utf-8')
    return store, data['products'], datetime.now(timezone.utc).isoformat()


def clothing_category(product):
    name = product['title'].lower()
    kind = product.get('product_type', '').lower()
    # Identify the actual garment before broad retailer labels such as Outerwear.
    text = name + ' ' + kind
    if re.search(r'\b(handkerchiefs?|hank(?:y|ie|ies))\b', text): return 'Handkerchiefs'
    if re.search(r'\b(socks?)\b', text): return 'Socks'
    if re.search(r'\b(boxers?)\b', text) and not re.search(r'\bboxer briefs?\b', text): return 'Boxers'
    if re.search(r'\b(trunks?)\b', text) and 'swim' not in text: return 'Trunks'
    if re.search(r'\b(briefs?)\b', text): return 'Briefs'
    if re.search(r'\b(panties|panty|bikinis?|hipsters?|thongs?)\b', text) and 'swim' not in text: return 'Panties'
    if re.search(r'\b(bras?|bralettes?)\b', text): return 'Bras'
    if re.search(r'\b(thermal|thermals)\b', text): return 'Thermals'
    if re.search(r'\b(innerwear|underwear|lingerie) sets?\b', text): return 'Innerwear Sets'
    if re.search(r'\bvests?\b', kind) or (re.search(r'\bvests?\b', name) and any(w in text for w in ['innerwear', 'undershirt', 'underwear'])): return 'Vests'
    if re.search(r'\b(leggings?|tights?)\b', text): return 'Leggings'
    if re.search(r'\b(swimwear|swimsuits?|swim shorts|swim trunks)\b', text): return 'Swimwear'
    if re.search(r'\b(nightwear|nightdress|nighty|sleepwear|pyjamas?|pajamas?)\b', text): return 'Nightwear'
    if any(word in kind for word in ['accessor', 'shoe', 'sneaker', 'wallet', 'belt', 'bag', 'cap', 'perfume', 'slipper', 'flip flop']):
        return None
    if re.search(r'\b(saree|sari)', text): return 'Sarees'
    if 'lehenga' in text: return 'Lehengas'
    if 'kurta set' in text or 'suit set' in text or 'suit with' in text or kind in {'suits', 'suit sets', 'kurta sets'}: return 'Kurta Sets'
    if 'kurta' in text or 'kurti' in text: return 'Kurtas'
    if 'co-ord' in text or 'coord' in text: return 'Co-ord Sets'
    if 'dungaree' in text or 'romper' in text: return 'Dungarees & Rompers'
    if 'jumpsuit' in name or 'playsuit' in name: return 'Jumpsuits'
    if 'dress' in name or 'gown' in name or kind in {'dress', 'dresses', 'gown'}: return 'Dresses'
    if 'jeans' in text: return 'Jeans'
    if 'skirt' in name or 'skort' in name or kind in {'skirt', 'skirts', 'skorts'}: return 'Skirts'
    if 'shorts' in name or kind == 'shorts': return 'Shorts'
    if 'cargo' in text: return 'Cargo Trousers'
    if 'jogger' in text or 'track pant' in text: return 'Joggers & Track Pants'
    if 'trouser' in text or 'chino' in text or 'culotte' in text: return 'Trousers'
    if 'hood' in name: return 'Hoodies'
    if 'jacket' in name or kind in {'jacket', 'jackets'}: return 'Jackets'
    if 'coat' in name or 'blazer' in name or kind == 'coat': return 'Coats & Blazers'
    if 'sweatshirt' in text: return 'Sweatshirts'
    if 'sweater' in text or 'cardigan' in text or 'pullover' in text: return 'Sweaters'
    if re.search(r'\b(tops?|blouse)\b', name): return 'Tops'
    if 'polo' in text: return 'Polo Shirts'
    if 't-shirt' in text or 'tshirt' in text or 'tee' in name: return 'T-Shirts'
    if 'shirt' in text: return 'Shirts'
    if 'top' in text or 'blouse' in text: return 'Tops'
    if 'lounge' in text or 'nightwear' in text or 'pyjama' in text: return 'Loungewear'
    return None


def audience_for(product, default):
    raw_tags = product.get('tags', [])
    tags = [str(t).strip().lower() for t in (raw_tags.split(',') if isinstance(raw_tags, str) else raw_tags)]
    title = product['title'].lower()
    if any(t in tags for t in ['boys', 'girls', 'kids', 'category_kids']) or re.search(r'\b(boys?|girls?|kids|baby|babies|infant|junior)\b', title): return 'Kids'
    if any(t in tags for t in ['women', 'category_women']) or 'women' in title: return 'Women'
    if any(t in tags for t in ['men', 'category_men']) or re.search(r"\bmen(?:'s)?\b", title): return 'Men'
    return default


def paise(value):
    return int(Decimal(str(value)) * 100)


def download_image(source):
    if urlsplit(source).hostname not in {'cdn.shopify.com', 'levi.in', 'uspoloassn.in', 'in.benetton.com', 'www.only.in', 'giniandjony.com', 'www.libas.in', 'www.jockey.in', 'xyxxcrew.com', 'www.jackjones.in', 'www.veromoda.in'}:
        raise ValueError('Unexpected image host')
    # Shopify transformation keeps locally imported files bounded without changing the product.
    url = source + ('&' if '?' in source else '?') + urlencode({'width': 720})
    stem = sha256(source.encode()).hexdigest()[:24]
    existing = list(ASSETS.glob(stem + '.*'))
    if existing: return '/products/brands/' + existing[0].name
    with urlopen(Request(url, headers={'User-Agent': 'ClothifyDemoCatalog/1.0'}), timeout=30) as response:
        content = response.read(5_000_001)
    if len(content) > 5_000_000: raise ValueError('Image too large')
    if content.startswith(b'\xff\xd8\xff'): ext = '.jpg'
    elif content.startswith(b'\x89PNG'): ext = '.png'
    elif content[:4] == b'RIFF' and content[8:12] == b'WEBP': ext = '.webp'
    else: raise ValueError('Unsupported product image')
    path = ASSETS / (stem + ext)
    path.write_bytes(content)
    return '/products/brands/' + path.name


def normalize(store, product, checked):
    _, brand, base, _, default = store
    category = clothing_category(product)
    audience = audience_for(product, default)
    variants = [v for v in product.get('variants', []) if v.get('available') and Decimal(v.get('price') or '0') > 0]
    if not category or not audience or not variants or not product.get('images'): return None
    variant = min(variants, key=lambda v: Decimal(v['price']))
    price = paise(variant['price'])
    mrp = paise(variant.get('compare_at_price') or variant['price'])
    if mrp < price: mrp = price
    option_names = {o['position']: o['name'].lower() for o in product.get('options', [])}
    variant_data = []
    for v in variants:
        dimensions = {option_names.get(i, ''): str(v.get(f'option{i}') or '') for i in range(1, 4)}
        size = next((value for label, value in dimensions.items() if 'size' in label or 'waist' in label), 'One Size')
        length = next((value for label, value in dimensions.items() if 'length' in label), '')
        if length: size += ' / L' + length
        color = next((value for label, value in dimensions.items() if label in {'color', 'colour', 'product colour'}), '')
        color = color or next((value for label, value in dimensions.items() if 'color' in label or 'colour' in label), 'As pictured')
        vp = paise(v['price'])
        variant_data.append(dict(source_variant_key=f'{urlsplit(base).hostname}:{v["id"]}', sku=v.get('sku') or '',
            size=size, color=color, price_paise=vp, mrp_paise=max(vp, paise(v.get('compare_at_price') or v['price'])),
            source_url=base + '/products/' + product['handle'] + '?variant=' + str(v['id']), active=True))
    return dict(source_key=f'{urlsplit(base).hostname}:{product["id"]}', name=product['title'].strip()[:180],
        brand=brand, audience=audience, category=category,
        description=f'{brand} {category.lower()} for {audience.lower()}. Official product listing: {product["title"].strip()}.' + (' Source variant availability is not synchronized; Clothify uses sample demo stock.' if product.get('source_stock_unknown') else ''),
        price_paise=price, mrp_paise=mrp,
        image_source_url=product['images'][0]['src'],
        source_url=base + '/products/' + product['handle'] + '?variant=' + str(variant['id']),
        price_variant=variant['title'], price_checked_at=checked,
        available_sizes=list(dict.fromkeys(v['title'] for v in variants))[:40],
        stock=20, is_demo=True, active=True, variant_data=variant_data, gallery_sources=[i['src'] for i in product['images'][:4]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cached', action='store_true', help='Reuse feed snapshots for development; preserves last-checked timestamps')
    parser.add_argument('--per-group', type=int, default=2, help='Styles per brand/audience/category')
    args = parser.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True); ASSETS.mkdir(parents=True, exist_ok=True)
    snapshot = ROOT / 'backend' / 'brand-catalog.json'
    old = {p['source_key']: p for p in json.loads(snapshot.read_text(encoding='utf-8'))} if snapshot.exists() else {}
    checked = datetime.now(timezone.utc).isoformat()
    candidates, failures = [], []
    if not args.cached:
        for base in dict.fromkeys(store[2] for store in STORES):
            if get_json(base + '/cart.js').get('currency') != 'INR':
                raise SystemExit('Unexpected storefront currency: ' + base)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [(store, pool.submit(fetch_feed, store, args.cached)) for store in STORES]
        for store, future in futures:
            try:
                source, products, fetched_at = future.result()
                for product in products:
                    entry = normalize(source, product, fetched_at)
                    if entry:
                        entry['size_guide'] = old.get(entry['source_key'], {}).get('size_guide', {'unit': 'cm', 'measurement_type': 'body', 'rows': [], 'source_url': entry['source_url'], 'note': 'Refer to this style on the brand website for its exact size chart.'})
                        if args.cached:
                            # A cache rerun must never imply the price was freshly checked online.
                            entry['price_checked_at'] = fetched_at
                        candidates.append(entry)
            except Exception as exc: failures.append({'source': store[0], 'error': str(exc)})
    seen, counts, selected = set(), Counter(), []
    for entry in candidates:
        group = (entry['brand'], entry['audience'], entry['category'])
        if entry['source_key'] in seen or counts[group] >= args.per_group: continue
        seen.add(entry['source_key']); counts[group] += 1; selected.append(entry)
    def assets(entry):
        entry['gallery'] = list(dict.fromkeys(download_image(src) for src in entry.pop('gallery_sources')))
        entry['image'] = entry['gallery'][0]
        return entry
    imported = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [(entry, pool.submit(assets, entry)) for entry in selected]
        for entry, future in futures:
            try:
                imported.append(future.result())
            except Exception as exc: failures.append({'source': entry['source_key'], 'error': str(exc)})
    # Do not silently publish a partial refresh if a source or image failed.
    if failures:
        print(json.dumps({'failures': failures}, indent=2)); raise SystemExit('Import incomplete; previous catalog kept. Retry after resolving failed sources.')
    if not imported or set(p['audience'] for p in imported) != {'Men', 'Women', 'Kids'}:
        raise SystemExit('Import did not cover men, women and kids; previous catalog kept.')
    imported.sort(key=lambda p: (p['audience'], p['category'], p['brand'], p['name']))
    snapshot.write_text(json.dumps(imported, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    report = {'products': len(imported), 'brands': sorted(set(p['brand'] for p in imported)),
        'categories': sorted(set(p['category'] for p in imported)), 'audiences': dict(Counter(p['audience'] for p in imported)),
        'downloaded_images': len({image for p in imported for image in p['gallery']}), 'variants': sum(len(p['variant_data']) for p in imported), 'price_checked_at': max(p['price_checked_at'] for p in imported),
        'earliest_source_check': min(p['price_checked_at'] for p in imported),
        'note': 'Demo inventory only. Prices are snapshots for the linked variant; automatic discounts only, no unverified coupon claims.'}
    (ROOT / 'backend' / 'catalog-report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__': main()
