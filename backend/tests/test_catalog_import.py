"""Regression checks for real-source catalog ingestion and truthful product counts."""
from pathlib import Path
import json
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from import_brand_catalog import audience_for, clothing_category, normalize
from collect_public_catalog import parse_collection
from expand_brand_catalog import select_candidates, discover


@pytest.mark.parametrize('title,kind,category', [
    ('Cotton Hankies Pack of 3','Accessories','Handkerchiefs'),
    ('Men Cotton Trunks','Trunks','Trunks'),
    ('Men Boxer Briefs','Innerwear','Briefs'),
    ('Cotton Boxers','Innerwear','Boxers'),
    ('Women Sports Bra','Innerwear','Bras'),
    ('Cotton Hipster Panties','Innerwear','Panties'),
    ('Men Thermal Vest','Innerwear','Thermals'),
    ('Cotton Socks','Accessories','Socks'),
    ('White Ribbed Vest Top','Tops & T-Shirts','Tops'),
    ('Leather Wallet','Wallet',None),
])
def test_essentials_categories(title,kind,category):
    assert clothing_category({'title':title,'product_type':kind}) == category


def test_explicit_audience_overrides_brand_default():
    assert audience_for({'title':'Kids cotton shirts','tags':['Women']},'Women') == 'Kids'
    assert audience_for({'title':'Men cotton kurta','tags':[]},'Women') == 'Men'
    assert audience_for({'title':'Cotton top','tags':'Women, Sale'},None) == 'Women'


def test_public_collection_preserves_exact_variant_prices_and_source_images():
    product={'id':123,'handle':'cotton-hankies','type':'Handkerchief','variants':[
        {'id':456,'price':32900,'name':'Cotton Handkerchief - Free Size','public_title':'Free Size','sku':'HK-3'}]}
    html='<script>Shopify.currency={"active":"INR"};var meta = '+json.dumps({'products':[product]})+';</script>'
    html+='<div data-product-handle="cotton-hankies"><a href="/products/cotton-hankies"><img src="//www.jockey.in/cdn/shop/files/hanky.jpg"></a><span class="price-item--regular">Rs. 399.00</span></div>'
    job=('jockey','Jockey','https://www.jockey.in','handkerchief','Men',2)
    rows=parse_collection(html,job)
    row=normalize(('jockey','Jockey','https://www.jockey.in',None,'Men'),rows[0],'2026-11-29T00:00:00+00:00')
    assert row['price_paise']==32900 and row['mrp_paise']==39900
    assert row['category']=='Handkerchiefs' and row['is_demo']
    assert row['variant_data'][0]['size']=='Free Size'
    assert row['variant_data'][0]['source_variant_key']=='www.jockey.in:456'
    assert row['gallery_sources']==['https://www.jockey.in/cdn/shop/files/hanky.jpg']
    assert 'sample demo stock' in row['description']
    with pytest.raises(ValueError):parse_collection(html.replace('INR','USD'),job)


def test_selection_counts_distinct_products_not_variants():
    def product(key,brand):return {'source_key':key,'brand':brand,'audience':'Men','category':'Briefs','variant_data':[{}, {}, {}]}
    old={'existing':product('existing','A')}
    one=product('one','A');two=product('two','A');three=product('three','B')
    rows=select_candidates([one,one,two,three,old['existing']],old,3)
    assert [p['source_key'] for p in rows]==['one','three']
    assert len(rows)+len(old)==3


def test_missing_cached_source_is_reported_without_network(tmp_path,monkeypatch):
    import expand_brand_catalog as expand
    monkeypatch.setattr(expand,'CACHE',tmp_path)
    monkeypatch.setattr(expand,'get_json',lambda url:pytest.fail('Unexpected network request'))
    rows,failures=discover(('jockey','Jockey','https://www.jockey.in',None,None),SimpleNamespace(cached=True))
    assert rows==[] and failures[0]['source']=='jockey'
