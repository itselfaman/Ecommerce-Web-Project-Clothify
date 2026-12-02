"""Cloud deployment compatibility without contacting external services."""
import json
import re
import httpx
import pytest
from sqlalchemy import select
from test_api import setup
from app.config import Settings, settings
from app.db import engine_options
from app.models import CatalogImportState, Product
from app import media, seed


def test_cloud_database_url_and_pooler_settings():
    config=Settings(database_url='postgres://test:test@db.example.com/postgres',secret_key='x'*32)
    assert config.database_url=='postgresql+psycopg://test:test@db.example.com/postgres'
    assert engine_options(config.database_url)['connect_args']['prepare_threshold'] is None
    assert 'connect_args' not in engine_options('sqlite://')


def test_brevo_otp_uses_https_and_preserves_email_scoped_code(setup,monkeypatch):
    client,_,cache,messages=setup
    monkeypatch.setattr(settings(),'email_provider','brevo')
    monkeypatch.setattr(settings(),'brevo_api_key','synthetic-brevo-key')
    monkeypatch.setattr(settings(),'email_from','Clothify <verified@example.com>')
    captured=[]
    class Transport:
        def __init__(self,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def post(self,url,**kwargs):
            captured.append((url,kwargs))
            return httpx.Response(201,request=httpx.Request('POST',url),json={'messageId':'synthetic'})
    monkeypatch.setattr('app.security.httpx.Client',Transport)
    result=client.post('/api/auth/request-otp',json={'email':'cloud-customer@example.com'})
    assert result.status_code==200 and result.json()['delivery']=='email'
    assert result.headers['cache-control']=='private, no-store'
    url,request=captured[0]
    assert url=='https://api.brevo.com/v3/smtp/email'
    assert request['json']['sender']['email']=='verified@example.com'
    assert request['json']['to']==[{'email':'cloud-customer@example.com'}]
    code=re.search(r'\b\d{6}\b',request['json']['textContent'])[0]
    assert not messages
    assert client.post('/api/auth/verify-otp',json={'email':'cloud-customer@example.com','otp':code,'password':'Long synthetic passphrase!'}).status_code==200


def test_brevo_failure_is_generic_and_does_not_create_account(setup,monkeypatch):
    client,_,_,_=setup
    monkeypatch.setattr(settings(),'email_provider','brevo')
    monkeypatch.setattr(settings(),'brevo_api_key','')
    result=client.post('/api/auth/request-otp',json={'email':'cloud-failed@example.com'})
    assert result.status_code==503 and 'not configured' in result.json()['detail']
    assert client.get('/api/auth/me').status_code==401


def test_remote_photo_storage_namespace_and_cleanup(monkeypatch):
    config=settings()
    monkeypatch.setattr(config,'media_backend','supabase')
    monkeypatch.setattr(config,'supabase_url','https://project.example.com')
    monkeypatch.setattr(config,'supabase_service_role_key','synthetic-storage-secret')
    monkeypatch.setattr(config,'supabase_storage_bucket','review-photos')
    calls=[]
    class Transport:
        def __init__(self,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def post(self,url,**kwargs):
            calls.append(('POST',url,kwargs))
            return httpx.Response(200,request=httpx.Request('POST',url))
        def delete(self,url,**kwargs):
            calls.append(('DELETE',url,kwargs))
            return httpx.Response(200,request=httpx.Request('DELETE',url))
    monkeypatch.setattr(media.httpx,'Client',Transport)
    name='a'*32+'.jpg'
    url=media.save_photo(name,b'validated-jpeg-bytes')
    assert url=='https://project.example.com/storage/v1/object/public/review-photos/'+name
    assert calls[0][2]['content']==b'validated-jpeg-bytes'
    media.delete_photo('https://unrelated.example.com/'+name)
    assert len(calls)==1
    media.delete_photo(url)
    assert calls[-1][0]=='DELETE' and '/object/review-photos/' in calls[-1][1]
    with pytest.raises(ValueError):media.save_photo('../not-a-photo',b'bytes')


def test_catalog_fingerprint_skips_unchanged_import_and_preserves_stock(setup,tmp_path,monkeypatch):
    _,factory,_,_=setup
    snapshot=tmp_path/'catalog.json'
    source={'source_key':'brand.example:123','name':'Synthetic Cloud Shirt','description':'Fixture only',
            'brand':'Fixture Brand','category':'Shirts','audience':'Men','price_paise':50000,'mrp_paise':60000,
            'image':'/products/fixture.jpg','stock':20,'is_demo':True,'active':True,'available_sizes':['M'],
            'variant_data':[{'source_variant_key':'brand.example:456','sku':'TEST','size':'M','color':'Blue','price_paise':50000,'mrp_paise':60000,'source_url':'https://brand.example/products/test','active':True}]}
    snapshot.write_text(json.dumps([source]))
    monkeypatch.setattr(seed,'SessionLocal',factory)
    monkeypatch.setenv('SEED_IF_CHANGED','true')
    seed.main(snapshot)
    with factory() as db:
        product=db.scalar(select(Product).where(Product.source_key==source['source_key']))
        product.stock=7;product.variants[0].stock=7
        db.commit()
        assert db.get(CatalogImportState,'brand-catalog') is not None
    seed.main(snapshot)
    with factory() as db:
        product=db.scalar(select(Product).where(Product.source_key==source['source_key']))
        assert product.stock==7 and product.variants[0].stock==7
