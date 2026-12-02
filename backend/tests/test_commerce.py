from datetime import datetime, timedelta, timezone
from io import BytesIO
import pytest
from fastapi import HTTPException
from PIL import Image
from test_api import ADDRESS, checkout, setup, signin, signature
from app import payments
from app.config import settings
from app.models import Order, OrderRequest, Product, ProductVariant


def provider_factory(calls=None, refund_status='processed'):
    calls = calls if calls is not None else []
    def provider(method,path,payload=None,headers=None):
        calls.append((method,path,payload,headers))
        if method=='POST' and path=='orders': return {'id':'order_provider_1',**payload}
        if method=='GET' and path.endswith('/payments'): return {'items':[]}
        if path.startswith('payments/') and method=='GET': return {'id':'pay_test_1','order_id':'order_provider_1','amount':100000,'currency':'INR','status':'captured'}
        if path.endswith('/refund') or path.startswith('refunds/'): return {'id':'rfnd_test_1','payment_id':'pay_test_1','amount':100000,'currency':'INR','status':refund_status}
        raise AssertionError((method,path))
    return provider


def paid_order(setup,monkeypatch,delivered=False,demo=False):
    client,factory,*_=setup
    if demo:
        with factory() as db: db.get(Product,1).is_demo=True;db.commit()
    order=checkout(setup,monkeypatch)
    monkeypatch.setattr(payments,'provider',provider_factory())
    response=client.post(f"/api/orders/{order['id']}/verify",json={'razorpay_payment_id':'pay_test_1','razorpay_signature':signature()})
    assert response.status_code==200,response.text
    if delivered:
        signin(client,factory,2)
        assert client.patch(f"/api/admin/orders/{order['id']}",json={'status':'shipped','tracking_number':'QA-TRACK'}).status_code==200
        assert client.patch(f"/api/admin/orders/{order['id']}",json={'status':'delivered','tracking_number':'QA-TRACK'}).status_code==200
        signin(client,factory)
    return order


def test_separate_variant_lines_prices_and_order_snapshots(setup,monkeypatch):
    client,factory,*_=setup;signin(client,factory,2)
    common=dict(price_paise=20000,mrp_paise=40000,stock=4,active=True)
    a=client.post('/api/admin/products/1/variants',json={**common,'size':'M','color':'Blue'}).json()
    b=client.post('/api/admin/products/1/variants',json={**common,'size':'L','color':'Red','price_paise':30000}).json()
    assert a['id']!=b['id'];signin(client,factory)
    client.put(f"/api/cart/variants/{a['id']}",json={'quantity':1})
    result=client.put(f"/api/cart/variants/{b['id']}",json={'quantity':2})
    assert len(result.json())==2 and {i['size'] for i in result.json()}=={'M','L'}
    monkeypatch.setattr(payments,'provider',provider_factory())
    response=client.post('/api/orders',json={'shipping_address':ADDRESS,'checkout_key':'variant-checkout-test-001'})
    assert response.status_code==201,response.text
    order=response.json();assert order['subtotal_paise']==80000 and order['shipping_paise']==4900 and order['amount_paise']==84900
    assert {i['variant_id'] for i in order['items']}=={a['id'],b['id']}
    with factory() as db:
        assert db.get(ProductVariant,a['id']).stock==3 and db.get(ProductVariant,b['id']).stock==2 and db.get(Product,1).stock==5
    assert client.put('/api/cart/1',json={'quantity':1}).status_code==422


def test_address_ownership_defaults_and_pin_state(setup):
    client,factory,*_=setup;signin(client,factory)
    first=client.post('/api/addresses',json=ADDRESS);assert first.status_code==201
    a=first.json();assert a['is_default'] is True
    b=client.post('/api/addresses',json={**ADDRESS,'label':'Work','is_default':True}).json()
    rows=client.get('/api/addresses').json();assert sum(r['is_default'] for r in rows)==1
    assert next(r for r in rows if r['id']==b['id'])['is_default']
    assert client.post('/api/addresses',json={**ADDRESS,'state':'Wrong State'}).status_code==422
    assert client.post('/api/addresses',json={**ADDRESS,'phone':'1234'}).status_code==422
    signin(client,factory,3);assert client.get('/api/addresses').json()==[]
    assert client.put(f"/api/addresses/{a['id']}",json=ADDRESS).status_code==404
    assert client.delete(f"/api/addresses/{a['id']}").status_code==404
    signin(client,factory);assert client.delete(f"/api/addresses/{b['id']}").status_code==200
    assert client.get('/api/addresses').json()[0]['is_default']


def test_shipping_policy_and_service_area(setup,monkeypatch):
    client,factory,*_=setup
    assert client.get('/api/delivery/110001?subtotal_paise=99899').json()['shipping_paise']==4900
    quote=client.get('/api/delivery/110001?subtotal_paise=99900').json()
    assert quote['shipping_paise']==0 and quote['carrier_verified'] is False and quote['earliest_date']<=quote['latest_date']
    monkeypatch.setattr(settings(),'serviceable_pincode_prefixes','7')
    assert client.get('/api/delivery/110001').json()['serviceable'] is False
    signin(client,factory);client.put('/api/cart/1',json={'quantity':2})
    monkeypatch.setattr(payments,'provider',lambda *a,**k:pytest.fail('Unserviceable address must not create a payment'))
    assert client.post('/api/orders',json={'shipping_address':ADDRESS,'checkout_key':'unserviceable-checkout-001'}).status_code==422
    with factory() as db:assert db.get(Product,1).stock==5


def test_gallery_size_guide_and_recommendations(setup):
    client,factory,*_=setup;signin(client,factory,2)
    assert client.put('/api/admin/products/1/gallery',json={'images':['/products/ml2.jpg','https://example.com/back.jpg']}).status_code==200
    guide={'unit':'cm','measurement_type':'garment','rows':[{'size':'M','chest':'100','waist':'80'}],'source_url':'https://example.com/chart','note':'Product-specific measurements'}
    assert client.put('/api/admin/products/1/size-guide',json=guide).status_code==200
    product=client.get('/api/products/1').json();assert len(product['gallery'])==2 and product['size_guide']['rows'][0]['chest']=='100'
    assert client.put('/api/admin/products/1/gallery',json={'images':['javascript:alert(1)']}).status_code==422
    assert client.put('/api/admin/products/1/size-guide',json={**guide,'source_url':'javascript:alert(1)'}).status_code==422
    with factory() as db:
        db.add(Product(name='Jeans for outfit',brand="Levi's",category='Jeans',audience='Men',price_paise=100000,image='/products/ml2.jpg',stock=4));db.commit()
    picks=client.get('/api/products/1/recommendations').json()['items'];assert len(picks)==1 and picks[0]['category']=='Jeans' and picks[0]['audience']=='Men'


def test_reviews_require_owned_paid_delivery_and_are_unique(setup,monkeypatch):
    client,factory,*_=setup;signin(client,factory)
    body={'rating':5,'title':'Great fit','body':'Fits comfortably and the fabric feels good.'}
    assert client.post('/api/products/1/reviews',json=body).status_code==403
    paid_order(setup,monkeypatch,delivered=True)
    assert client.get('/api/products/1/review-eligibility').json()['eligible']
    response=client.post('/api/products/1/reviews',json=body);assert response.status_code==201,response.text
    assert response.json()['verified_purchase'] and not response.json()['is_demo']
    assert client.post('/api/products/1/reviews',json=body).status_code==409
    assert client.get('/api/products/1/reviews').json()['average_rating']==5
    signin(client,factory,3);assert client.post('/api/products/1/reviews',json=body).status_code==403
    assert client.delete(f"/api/reviews/{response.json()['id']}").status_code==404


def test_review_photos_are_validated_bounded_and_metadata_removed(setup,monkeypatch,tmp_path):
    client,factory,*_=setup;monkeypatch.setattr(settings(),'upload_dir',str(tmp_path))
    paid_order(setup,monkeypatch,delivered=True)
    r=client.post('/api/products/1/reviews',json={'rating':4,'body':'Good fit and comfortable to wear.'}).json();url=f"/api/reviews/{r['id']}/photos"
    assert client.post(url,files={'file':('bad.jpg',b'<svg onload="alert(1)"/>','image/jpeg')}).status_code==422
    image=Image.new('RGB',(32,32),'blue');meta=Image.Exif();meta[271]='Private camera metadata'
    buffer=BytesIO();image.save(buffer,'JPEG',exif=meta);raw=buffer.getvalue()
    for _ in range(3):assert client.post(url,files={'file':('photo.jpg',raw,'image/jpeg')}).status_code==201
    assert client.post(url,files={'file':('fourth.jpg',raw,'image/jpeg')}).status_code==409
    files=list(tmp_path.glob('*.jpg'));assert len(files)==3 and not Image.open(files[0]).getexif()
    signin(client,factory,3);assert client.post(url,files={'file':('photo.jpg',raw,'image/jpeg')}).status_code==404
    signin(client,factory);assert client.delete(f"/api/reviews/{r['id']}").status_code==200 and list(tmp_path.glob('*.jpg'))==[]


def test_demo_reviews_do_not_become_real_purchase_ratings(setup,monkeypatch):
    client,*_=setup;paid_order(setup,monkeypatch,delivered=True,demo=True)
    r=client.post('/api/products/1/reviews',json={'rating':5,'body':'A clearly identified demo purchase review.'});assert r.status_code==201 and r.json()['is_demo']
    summary=client.get('/api/products/1/reviews').json();assert summary['average_rating'] is None and summary['demo_average_rating']==5


def test_paid_cancellation_refund_and_stock_release_are_idempotent(setup,monkeypatch):
    client,factory,*_=setup;order=paid_order(setup,monkeypatch)
    request=client.post(f"/api/orders/{order['id']}/requests",json={'kind':'cancellation','reason':'I selected the wrong clothing size.'}).json();signin(client,factory,2)
    assert client.patch(f"/api/admin/orders/{order['id']}",json={'status':'shipped','tracking_number':'TRACK'}).status_code==409
    calls=[];monkeypatch.setattr(payments,'provider',provider_factory(calls))
    for _ in range(2):
        response=client.patch(f"/api/admin/requests/{request['id']}",json={'action':'approve','note':'Cancellation approved.'});assert response.status_code==200,response.text
        assert response.json()['refund_status']=='processed'
    refunds=[c for c in calls if c[0]=='POST' and c[1].endswith('/refund')]
    assert len(refunds)==1 and refunds[0][3]['X-Refund-Idempotency']==request['id']
    with factory() as db:assert db.get(Product,1).stock==5
    dash=client.get('/api/admin/dashboard').json();assert dash['gross_paid_paise']==100000 and dash['refunded_paise']==100000 and dash['net_paid_paise']==0


def test_refund_unknown_network_outcome_stays_pending_and_retries_same_key(setup,monkeypatch):
    client,factory,*_=setup;order=paid_order(setup,monkeypatch)
    r=client.post(f"/api/orders/{order['id']}/requests",json={'kind':'cancellation','reason':'Please cancel this complete order.'}).json();signin(client,factory,2)
    calls=[];normal=provider_factory(calls);keys=[]
    def failure(method,path,payload=None,headers=None):
        if path.endswith('/refund'):keys.append(headers['X-Refund-Idempotency']);raise HTTPException(502,'Temporary provider timeout')
        return normal(method,path,payload,headers)
    monkeypatch.setattr(payments,'provider',failure)
    assert client.patch(f"/api/admin/requests/{r['id']}",json={'action':'approve'}).status_code==502
    with factory() as db:
        saved=db.get(OrderRequest,r['id']);assert saved.status=='approved' and saved.refund_status=='pending'
        assert db.get(Order,order['id']).status=='cancelled' and db.get(Product,1).stock==5
    monkeypatch.setattr(payments,'provider',normal)
    retry=client.patch(f"/api/admin/requests/{r['id']}",json={'action':'retry_refund'});assert retry.status_code==200 and retry.json()['refund_status']=='processed'
    assert next(c for c in calls if c[1].endswith('/refund'))[3]['X-Refund-Idempotency']==keys[0]
    with factory() as db:assert db.get(Product,1).stock==5


def test_unpaid_cancellation_late_capture_is_refunded_without_double_stock(setup,monkeypatch):
    client,factory,*_=setup;order=checkout(setup,monkeypatch);monkeypatch.setattr(payments,'provider',provider_factory())
    r=client.post(f"/api/orders/{order['id']}/requests",json={'kind':'cancellation','reason':'I do not want to complete this purchase.'}).json()
    assert client.get(f"/api/orders/{order['id']}/payment").status_code==409
    signin(client,factory,2)
    result=client.patch(f"/api/admin/requests/{r['id']}",json={'action':'approve'});assert result.status_code==200 and result.json()['refund_status']=='not_required'
    signin(client,factory)
    late=client.post(f"/api/orders/{order['id']}/verify",json={'razorpay_payment_id':'pay_test_1','razorpay_signature':signature()});assert late.status_code==200,late.text
    assert late.json()['status']=='cancelled'
    with factory() as db:assert db.get(Product,1).stock==5 and db.get(OrderRequest,r['id']).refund_status=='processed'
    assert client.get('/api/cart').json()[0]['amount']==2


def test_return_window_received_goods_and_refund_flow(setup,monkeypatch):
    client,factory,*_=setup;order=paid_order(setup,monkeypatch,delivered=True)
    request=client.post(f"/api/orders/{order['id']}/requests",json={'kind':'return','reason':'The fit is different from what I expected.'});assert request.status_code==201,request.text
    rid=request.json()['id'];signin(client,factory,2)
    approved=client.patch(f'/api/admin/requests/{rid}',json={'action':'approve'});assert approved.status_code==200 and approved.json()['refund_status']=='not_started'
    with factory() as db:assert db.get(Product,1).stock==3
    received=client.patch(f'/api/admin/requests/{rid}',json={'action':'receive_return'});assert received.status_code==200 and received.json()['refund_status']=='processed'
    with factory() as db:assert db.get(Product,1).stock==5 and db.get(Order,order['id']).status=='returned'
    assert client.patch(f'/api/admin/requests/{rid}',json={'action':'receive_return'}).status_code==409


def test_expired_return_and_request_ownership(setup,monkeypatch):
    client,factory,*_=setup;order=paid_order(setup,monkeypatch,delivered=True)
    with factory() as db:db.get(Order,order['id']).delivered_at=datetime.now(timezone.utc)-timedelta(days=8);db.commit()
    assert client.post(f"/api/orders/{order['id']}/requests",json={'kind':'return','reason':'I would like to return the order.'}).status_code==409
    signin(client,factory,3)
    assert client.post(f"/api/orders/{order['id']}/requests",json={'kind':'return','reason':'I would like to return this other order.'}).status_code==404
    assert client.get('/api/admin/dashboard').status_code==403


def test_review_moderation_and_live_demo_dashboard_separation(setup,monkeypatch):
    client,factory,*_=setup;paid_order(setup,monkeypatch,delivered=True,demo=True)
    r=client.post('/api/products/1/reviews',json={'rating':5,'body':'A test review for moderation checks.'}).json();signin(client,factory,2)
    real=client.get('/api/admin/dashboard').json();demo=client.get('/api/admin/dashboard?demo=true').json()
    assert real['gross_paid_paise']==0 and demo['gross_paid_paise']==100000 and demo['popular_products'][0]['units']==2
    assert client.patch(f"/api/admin/reviews/{r['id']}",json={'visible':False}).status_code==200
    assert client.get('/api/products/1/reviews').json()['total']==0


def test_existing_order_variant_cannot_be_renamed(setup,monkeypatch):
    client,factory,*_=setup;order=paid_order(setup,monkeypatch);signin(client,factory,2)
    product=client.get('/api/admin/products').json()[0];variant=next(v for v in product['variants'] if v['id']==order['items'][0]['variant_id'])
    assert client.put(f"/api/admin/variants/{variant['id']}",json={**variant,'size':'Changed size'}).status_code==409


def test_rejected_unpaid_cancellation_can_resume_payment(setup,monkeypatch):
    client,factory,*_=setup
    order=checkout(setup,monkeypatch)
    r=client.post(f"/api/orders/{order['id']}/requests",json={'kind':'cancellation','reason':'I requested cancellation by mistake.'}).json()
    signin(client,factory,2)
    assert client.patch(f"/api/admin/requests/{r['id']}",json={'action':'reject','note':'Customer wants to continue.'}).status_code==200
    signin(client,factory)
    assert client.get(f"/api/orders/{order['id']}/payment").status_code==200
    with factory() as db:assert db.get(Product,1).stock==3


def test_catalog_variant_seed_preserves_stock_after_reservations(setup):
    from app.seed import seed_variants
    from app.commerce_services import sync_product
    from sqlalchemy import select
    _,factory,*_=setup
    source=[dict(source_variant_key=f'catalog:{i}',size=size,color='Blue',price_paise=50000,mrp_paise=100000,source_url='https://example.com/product',sku=str(i),active=True) for i,size in enumerate(['S','M','L'])]
    with factory() as db:
        p=db.get(Product,1)
        seed_variants(db,p,source);db.commit()
        assert p.stock==5
        variants=db.scalars(select(ProductVariant).where(ProductVariant.product_id==1)).all()
        assert len(variants)==3 and sum(v.stock for v in variants)==5
        variants[0].stock-=1;sync_product(db,p);db.commit()
        seed_variants(db,p,source);db.commit()
        assert p.stock==4
        assert len(db.scalars(select(ProductVariant).where(ProductVariant.product_id==1)).all())==3


def test_signed_refund_webhook_reconciles_pending_refund_once(setup,monkeypatch):
    import json,hashlib,hmac
    client,factory,*_=setup
    order=paid_order(setup,monkeypatch)
    r=client.post(f"/api/orders/{order['id']}/requests",json={'kind':'cancellation','reason':'Please cancel and refund this order.'}).json()
    signin(client,factory,2)
    monkeypatch.setattr(payments,'provider',provider_factory(refund_status='pending'))
    response=client.patch(f"/api/admin/requests/{r['id']}",json={'action':'approve'})
    assert response.json()['refund_status']=='pending'
    monkeypatch.setattr(payments,'provider',provider_factory(refund_status='processed'))
    raw=json.dumps({'event':'refund.processed','payload':{'refund':{'entity':{'id':'rfnd_test_1','receipt':r['id']}}}}).encode()
    sig=hmac.new(b'test-webhook-secret',raw,hashlib.sha256).hexdigest()
    for _ in range(2):assert client.post('/api/payments/webhook',content=raw,headers={'x-razorpay-signature':sig}).status_code==200
    with factory() as db:assert db.get(OrderRequest,r['id']).refund_status=='processed' and db.get(Product,1).stock==5
