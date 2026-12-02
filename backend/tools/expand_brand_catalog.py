"""Expand the demo catalog toward a target using real, deduplicated brand listings.
Never fabricates products, prices or stock availability. Existing products survive
source outages. --cached avoids feed requests but still downloads missing images.
"""
import argparse
from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import json
import time
from urllib.error import HTTPError

from import_brand_catalog import ROOT, CACHE, ASSETS, STORES, get_json, normalize, download_image

SOURCES = list({s[2]: (s[0] if not s[0].startswith('libas-') else 'libas', s[1], s[2], None, s[4]) for s in STORES}.values())
SOURCES += [('jockey', 'Jockey', 'https://www.jockey.in', None, None),
            ('xyxx', 'XYXX', 'https://xyxxcrew.com', None, 'Men'),
            ('jackjones', 'JACK & JONES', 'https://www.jackjones.in', None, 'Men'),
            ('veromoda', 'VERO MODA', 'https://www.veromoda.in', None, 'Women')]
LEGACY = {'libas': ['libas-all', 'libas-page2', 'libas-page3', 'libas-3-piece-co-ord']}


def read_cache(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    return data['products'], data.get('fetched_at') or datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()


def discover(store, args):
    key, brand, base, _, _ = store
    found, errors, seen = [], [], set()
    def add(products, checked):
        for product in products:
            if product['id'] in seen:
                continue
            seen.add(product['id'])
            try:
                row = normalize(store, product, checked)
                if row:
                    found.append(row)
            except (ValueError, KeyError, TypeError) as exc:
                errors.append({'source': key, 'product': product.get('id'), 'error': str(exc)})
    # Preserve earlier collection samples as well as paginated bulk caches.
    cache_files = [CACHE / (name + '.json') for name in LEGACY.get(key, [key])]
    cache_files += sorted(CACHE.glob(key + '-bulk-page-*.json'))
    for path in cache_files:
        if path.exists():
            add(*read_cache(path))
    public_cache = CACHE / (key + '-public.json')
    public_files=([public_cache] if public_cache.exists() else [])+sorted(CACHE.glob(key+'*-progress.json'))
    for public_file in public_files:
        for entry in json.loads(public_file.read_text(encoding='utf-8'))['entries']:
            add([entry['product']], entry['checked'])
    if args.cached:
        if not seen:
            errors.append({'source': key, 'error': 'No cached feed; live access is required.'})
        return found, errors
    try:
        if get_json(base + '/cart.js').get('currency') != 'INR':
            raise ValueError('Storefront currency is not INR')
        previous_ids = None
        for page in range(1, args.max_pages + 1):
            path = CACHE / f'{key}-bulk-page-{page:04d}.json'
            if path.exists():
                products, checked = read_cache(path)
            else:
                data = get_json(base + f'/products.json?limit=250&page={page}')
                products = data['products']
                checked = datetime.now(timezone.utc).isoformat()
                path.write_text(json.dumps({'products': products, 'fetched_at': checked}), encoding='utf-8')
            ids = {p['id'] for p in products}
            if not products or ids == previous_ids:
                break
            previous_ids = ids
            add(products, checked)
            print(f'{brand}: page {page}, {len(found)} eligible unique listings', flush=True)
            if len(products) < 250 or len(found) >= args.target:
                break
    except Exception as exc:
        errors.append({'source': key, 'error': str(exc), 'cached_candidates_retained': len(found)})
    return found, errors


def select_candidates(candidates, existing, target):
    groups = defaultdict(deque)
    seen = set(existing)
    for row in candidates:
        if row['source_key'] not in seen:
            seen.add(row['source_key'])
            groups[(row['brand'], row['audience'], row['category'])].append(row)
    # Round-robin preserves category/brand variety instead of filling with one feed.
    selected = []
    while groups and len(existing) + len(selected) < target:
        for group in list(groups):
            selected.append(groups[group].popleft())
            if not groups[group]:
                del groups[group]
            if len(existing) + len(selected) >= target:
                break
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', type=int, default=10000)
    parser.add_argument('--max-pages', type=int, default=100)
    parser.add_argument('--gallery-images', type=int, default=2)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--image-mode', choices=['local', 'remote'], default='local', help='Remote mode imports official image URLs for a large catalog without downloading every full photo')
    parser.add_argument('--cached', action='store_true')
    parser.add_argument('--discover-only', action='store_true')
    args = parser.parse_args()
    if not 1 <= args.target <= 100000 or not 1 <= args.max_pages <= 400 or not 1 <= args.gallery_images <= 4 or not 1 <= args.workers <= 8:
        parser.error('Invalid bounds: target 1..100000, pages 1..400, galleries 1..4, workers 1..8')
    CACHE.mkdir(parents=True, exist_ok=True)
    ASSETS.mkdir(parents=True, exist_ok=True)
    snapshot = ROOT / 'backend' / 'brand-catalog.json'
    existing = {row['source_key']: row for row in json.loads(snapshot.read_text(encoding='utf-8'))}
    candidates, errors = [], []
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [(store, pool.submit(discover, store, args)) for store in SOURCES]
        for store, future in futures:
            rows, failures = future.result()
            candidates.extend(rows); errors.extend(failures)
            print(f'{store[1]}: {len(rows)} eligible candidates', flush=True)
    selected = select_candidates(candidates, existing, args.target + 200)
    discovery = {'target': args.target, 'existing_products': len(existing), 'unique_eligible_candidates': len({r['source_key'] for r in candidates}), 'new_selected': len(selected), 'source_failures': errors}
    (ROOT / 'backend' / 'catalog-discovery-report.json').write_text(json.dumps(discovery, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(discovery), flush=True)
    if args.discover_only:
        return
    def assets(row):
        sources = row.pop('gallery_sources')[:args.gallery_images]
        if args.image_mode == 'remote':
            allowed = {'cdn.shopify.com', *(s[2].split('/')[2] for s in SOURCES)}
            if any(not src.startswith('https://') or src.split('/')[2] not in allowed for src in sources):
                raise ValueError('Unexpected remote image host')
            row['gallery'] = list(dict.fromkeys(sources))
        else:
            row['gallery'] = list(dict.fromkeys(download_image(src) for src in sources))
        row['image'] = row['gallery'][0]
        if len(row['image'])>500 or any(len(v['size'])>80 or len(v['color'])>80 or len(v['sku'])>120 for v in row['variant_data']):
            raise ValueError('Source field exceeds database bounds')
        row['size_guide'] = {'unit': 'cm', 'measurement_type': 'body', 'rows': [], 'source_url': row['source_url'], 'note': 'Use this exact style on the official brand site for its size chart.'}
        # Unusual duplicate source options must not violate database size/color keys.
        combos = set()
        unique_variants = []
        for variant in row['variant_data']:
            combo = (variant['size'], variant['color'])
            if combo not in combos:
                unique_variants.append(variant); combos.add(combo)
        row['variant_data'] = unique_variants
        return row
    added = 0
    failed_images = 0
    # Bounded batches avoid scheduling thousands of requests after a CDN outage.
    for start in range(0, len(selected), 24):
        if len(existing)>=args.target:break
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = [(row, pool.submit(assets, row)) for row in selected[start:start + 24]]
            for row, future in futures:
                try:
                    entry = future.result()
                    if len(existing)<args.target:
                        existing[entry['source_key']] = entry; added += 1
                except Exception as exc:
                    failed_images += 1
                    errors.append({'source': row['source_key'], 'error': str(exc), 'stage': 'image'})
        print(f'Images: {min(start + 24, len(selected))}/{len(selected)}; added {added}; failed {failed_images}', flush=True)
        if failed_images >= 10:
            errors.append({'stage': 'image', 'error': 'Stopped remaining downloads after 10 failures; existing products retained.'})
            break
    imported = sorted(existing.values(), key=lambda p: (p['audience'], p['category'], p['brand'], p['source_key']))
    staging = snapshot.with_suffix('.json.tmp')
    staging.write_text(json.dumps(imported, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    staging.replace(snapshot)
    report = {'products': len(imported), 'target_products': args.target, 'target_reached': len(imported) >= args.target, 'shortfall': max(0, args.target - len(imported)), 'added_this_run': added,
        'brands': sorted({p['brand'] for p in imported}), 'brand_counts': dict(Counter(p['brand'] for p in imported)),
        'categories': sorted({p['category'] for p in imported}), 'category_counts': dict(Counter(p['category'] for p in imported)),
        'audiences': dict(Counter(p['audience'] for p in imported)), 'image_references': len({image for p in imported for image in p['gallery']}), 'downloaded_images': len({image for p in imported for image in p['gallery'] if image.startswith('/products/')}),
        'variants': sum(len(p['variant_data']) for p in imported), 'remote_images': len({image for p in imported for image in p['gallery'] if image.startswith('https://')}), 'price_checked_at': max(p['price_checked_at'] for p in imported),
        'earliest_source_check': min(p['price_checked_at'] for p in imported), 'source_failures': errors,
        'collection_failures': json.loads((CACHE/'public-discovery-report.json').read_text(encoding='utf-8')).get('failures',[]) if (CACHE/'public-discovery-report.json').exists() else [],
        'note': 'Real source-attributed product listings; sample demo stock only. Prices are source snapshots, not current-price guarantees. Sizes are variants, not extra products. No fabricated listings were added to meet the target.'}
    (ROOT / 'backend' / 'catalog-report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__':
    main()
