import os
os.environ['SECRET_KEY'] = 'test-only-secret-key-at-least-32-characters'
os.environ['DATABASE_URL'] = 'sqlite://'
os.environ['SMTP_STARTTLS'] = 'false'
os.environ['SMTP_USERNAME'] = ''
os.environ['SMTP_PASSWORD'] = ''
os.environ['RAZORPAY_KEY_ID'] = 'rzp_test_example'
os.environ['RAZORPAY_KEY_SECRET'] = 'test-payment-secret'
os.environ['RAZORPAY_WEBHOOK_SECRET'] = 'test-webhook-secret'

import hashlib
import hmac
import json
import re
import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.db import Base, get_db
from app.main import app
from app.models import CartItem, Order, Product, User
from app.security import digest, get_redis, session_token
from app import payments

ORIGIN = {'origin': 'http://localhost:5173'}
ADDRESS = dict(name='QA Customer', phone='9000000000', line1='123 Synthetic Test Street', line2='', city='New Delhi', state='Delhi', pincode='110001', label='Home', is_default=False)


@pytest.fixture()
def setup(monkeypatch):
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    cache = fakeredis.FakeRedis(decode_responses=True)
    messages = []
    class SMTP:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def send_message(self, message): messages.append(message)
    monkeypatch.setattr('app.security.smtplib.SMTP', SMTP)
    monkeypatch.setattr('app.shipping.lookup_pin', lambda pin, cache: {'pincode': pin, 'district': 'Central Delhi', 'state': 'Delhi', 'postal_verified': True, 'post_offices': ['Test office']})
    monkeypatch.setattr('app.commerce_routes.lookup_pin', lambda pin, cache: {'pincode': pin, 'district': 'Central Delhi', 'state': 'Delhi', 'postal_verified': True, 'post_offices': ['Test office']})
    def db_override():
        with factory() as db: yield db
    app.dependency_overrides[get_db] = db_override
    app.dependency_overrides[get_redis] = lambda: cache
    with factory() as db:
        db.add_all([User(id=1, email='user@example.com', name='Customer', role='user'),
            User(id=2, email='admin@example.com', name='Admin', role='admin'),
            User(id=3, email='other@example.com', name='Other', role='user'),
            Product(id=1, name='Blue shirt', description='Soft cotton', category='Shirts', brand="Levi's", audience='Men', mrp_paise=100000, price_paise=50000, image='/products/ml2.jpg', stock=5),
            Product(id=2, name='Red dress', description='Evening dress', category='Dresses', brand='ONLY', audience='Women', mrp_paise=150000, price_paise=150000, image='/products/ld1.jpg', stock=3)])
        db.commit()
    with TestClient(app, headers=ORIGIN) as client:
        yield client, factory, cache, messages
    app.dependency_overrides.clear()
    engine.dispose()


def signin(client, factory, uid=1):
    with factory() as db:
        client.cookies.set('clothify_session', session_token(db.get(User, uid)))


def provider_mock(method, path, payload=None):
    if method == 'POST': return {'id': 'order_provider_1', **payload}
    return {'id': path.split('/')[-1], 'order_id': 'order_provider_1', 'amount': 100000, 'currency': 'INR', 'status': 'captured'}


def checkout(setup, monkeypatch):
    client, factory, _, _ = setup
    signin(client, factory)
    monkeypatch.setattr(payments, 'provider', provider_mock)
    assert client.put('/api/cart/1', json={'quantity': 2}).status_code == 200
    response = client.post('/api/orders', json={'shipping_address': ADDRESS, 'checkout_key': 'checkout-test-key-1234'})
    assert response.status_code == 201, response.text
    return response.json()


def signature(payment_id='pay_test_1'):
    return hmac.new(b'test-payment-secret', f'order_provider_1|{payment_id}'.encode(), hashlib.sha256).hexdigest()


def test_otp_delivery_expiry_single_use_and_session(setup):
    client, factory, cache, messages = setup
    assert client.post('/api/auth/request-otp', json={'email': 'new@example.com'}).status_code == 200
    code = re.search(r'\b\d{6}\b', messages[0].get_content())[0]
    key = hashlib.sha256(b'new@example.com').hexdigest()
    assert 0 < cache.ttl(f'otp:code:{key}') <= 300
    assert cache.get(f'otp:code:{key}') == digest('new@example.com', code)
    body = {'email': 'new@example.com', 'otp': code, 'name': 'New Customer', 'password': 'Synthetic passphrase 123!'}
    response = client.post('/api/auth/verify-otp', json=body)
    assert response.status_code == 200
    assert response.json()['role'] == 'user'
    assert 'HttpOnly' in response.headers['set-cookie']
    assert client.get('/api/auth/me').json()['name'] == 'New Customer'
    assert client.post('/api/auth/verify-otp', json=body).status_code == 400
    assert client.post('/api/auth/logout').status_code == 200
    assert client.get('/api/auth/me').status_code == 401


def test_otp_response_identifies_local_inbox(setup, monkeypatch):
    from app.config import settings
    client, _, _, messages = setup
    monkeypatch.setattr(settings(), 'smtp_host', 'mailpit')
    monkeypatch.setattr(settings(), 'smtp_port', 1025)
    response = client.post('/api/auth/request-otp', json={'email': 'local-inbox@example.com'})
    assert response.status_code == 200
    assert response.json()['delivery'] == 'local'
    assert 'not your personal email inbox' in response.json()['message']
    assert len(messages) == 1
    monkeypatch.setattr(settings(), 'smtp_host', 'smtp.gmail.com')
    monkeypatch.setattr(settings(), 'smtp_port', 587)
    response = client.post('/api/auth/request-otp', json={'email': 'real-inbox@example.com'})
    assert response.status_code == 200
    assert response.json()['delivery'] == 'email'
    assert 'spam folder' in response.json()['message']


def test_verified_registration_then_password_login(setup):
    client, factory, _, messages = setup
    email = 'password-new@example.com'
    password = 'A long synthetic passphrase 123!'
    assert client.post('/api/auth/login', json={'email': email, 'password': password}).status_code == 401
    client.post('/api/auth/request-otp', json={'email': email}).raise_for_status()
    code = re.search(r'\b\d{6}\b', messages[-1].get_content())[0]
    result = client.post('/api/auth/verify-otp', json={'email': email, 'otp': code, 'password': password})
    assert result.status_code == 200
    assert 'password' not in result.json() and 'password_hash' not in result.json()
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user.password_hash.startswith('pbkdf2_sha256$600000$')
        assert password not in user.password_hash
    client.post('/api/auth/logout').raise_for_status()
    assert client.post('/api/auth/login', json={'email': email.upper(), 'password': password}).status_code == 200
    assert client.get('/api/auth/me').json()['email'] == email
    assert len(messages) == 1  # Password login does not send another OTP.


def test_password_needs_email_verification_and_valid_length(setup):
    client, factory, _, _ = setup
    body = {'email': 'unverified@example.com', 'otp': '123456', 'password': 'Valid long passphrase 123!'}
    assert client.post('/api/auth/verify-otp', json=body).status_code == 400
    body['password'] = 'short'
    assert client.post('/api/auth/verify-otp', json=body).status_code == 422
    with factory() as db:
        assert db.scalar(select(User).where(User.email == body['email'])) is None
    assert client.post('/api/auth/login', json={'email': 'user@example.com', 'password': 'Valid long passphrase 123!'}).status_code == 401


def test_otp_password_reset_revokes_old_sessions(setup):
    from app.security import hash_password
    client, factory, _, messages = setup
    with factory() as db:
        db.get(User, 1).password_hash = hash_password('Original passphrase 123!')
        db.commit()
    client.post('/api/auth/login', json={'email': 'user@example.com', 'password': 'Original passphrase 123!'}).raise_for_status()
    old_cookie = client.cookies.get('clothify_session')
    bad_reset = {'email': 'user@example.com', 'otp': '123456', 'password': 'Replacement passphrase 456!'}
    assert client.post('/api/auth/verify-otp', json=bad_reset).status_code == 400
    client.post('/api/auth/request-otp', json={'email': 'user@example.com'}).raise_for_status()
    bad_reset['otp'] = re.search(r'\b\d{6}\b', messages[-1].get_content())[0]
    client.post('/api/auth/verify-otp', json=bad_reset).raise_for_status()
    assert client.get('/api/auth/me').status_code == 200
    client.cookies.clear()
    client.cookies.set('clothify_session', old_cookie)
    assert client.get('/api/auth/me').status_code == 401
    assert client.post('/api/auth/login', json={'email': 'user@example.com', 'password': 'Original passphrase 123!'}).status_code == 401
    assert client.post('/api/auth/login', json={'email': 'user@example.com', 'password': bad_reset['password']}).status_code == 200
    assert client.post('/api/auth/verify-otp', json=bad_reset).status_code == 400


def test_password_login_generic_error_and_rate_limits(setup):
    client, _, cache, _ = setup
    body = {'email': 'missing@example.com', 'password': 'wrong'}
    missing = client.post('/api/auth/login', json=body)
    existing = client.post('/api/auth/login', json={**body, 'email': 'user@example.com'})
    assert missing.status_code == existing.status_code == 401
    assert missing.json() == existing.json()
    for _ in range(9):
        assert client.post('/api/auth/login', json=body).status_code == 401
    assert client.post('/api/auth/login', json=body).status_code == 429
    assert 0 < cache.ttl('password:email:' + hashlib.sha256(body['email'].encode()).hexdigest()) <= 900


def test_otp_wrong_attempts_cooldown_and_expired(setup):
    client, _, cache, messages = setup
    client.post('/api/auth/request-otp', json={'email': 'user@example.com'})
    assert client.post('/api/auth/request-otp', json={'email': 'user@example.com'}).status_code == 429
    code = re.search(r'\b\d{6}\b', messages[0].get_content())[0]
    wrong = '000000' if code != '000000' else '999999'
    for _ in range(5):
        assert client.post('/api/auth/verify-otp', json={'email': 'user@example.com', 'otp': wrong}).status_code == 400
    assert client.post('/api/auth/verify-otp', json={'email': 'user@example.com', 'otp': code}).status_code == 400
    key = hashlib.sha256(b'user@example.com').hexdigest()
    cache.delete(f'otp:code:{key}')
    assert client.post('/api/auth/verify-otp', json={'email': 'user@example.com', 'otp': code}).status_code == 400


def test_otp_resend_does_not_reset_attempts(setup):
    client, _, cache, messages = setup
    client.post('/api/auth/request-otp', json={'email': 'user@example.com'})
    code = re.search(r'\b\d{6}\b', messages[-1].get_content())[0]
    wrong = '000000' if code != '000000' else '999999'
    client.post('/api/auth/verify-otp', json={'email': 'user@example.com', 'otp': wrong})
    key = hashlib.sha256(b'user@example.com').hexdigest()
    cache.delete(f'otp:cooldown:{key}')
    client.post('/api/auth/request-otp', json={'email': 'user@example.com'})
    assert cache.get(f'otp:attempts:{key}') == '1'


def test_filters_pagination_and_invalid_range(setup):
    client, *_ = setup
    assert client.get('/api/products?q=shirt&category=shirts&min_price=40000&max_price=60000').json()['total'] == 1
    assert client.get('/api/products?q=nonexistent').json()['total'] == 0
    assert client.get('/api/products?limit=1&page=2').json()['items'][0]['id'] == 2
    assert client.get('/api/products?min_price=200&max_price=100').status_code == 422
    assert client.get('/api/products?q=%25').json()['total'] == 0


def test_cart_wishlist_ownership_and_stock(setup):
    client, factory, *_ = setup
    assert client.get('/api/cart').status_code == 401
    signin(client, factory)
    assert client.put('/api/cart/1', json={'quantity': 2}).json()[0]['amount'] == 2
    assert client.put('/api/cart/1', json={'quantity': 6}).status_code == 409
    assert client.put('/api/cart/1', json={'quantity': -1}).status_code == 422
    assert len(client.put('/api/wishlist/1').json()) == 1
    assert len(client.put('/api/wishlist/1').json()) == 1
    signin(client, factory, 3)
    assert client.get('/api/cart').json() == []
    assert client.get('/api/wishlist').json() == []
    signin(client, factory)
    assert client.get('/api/cart').json()[0]['amount'] == 2
    assert client.delete('/api/wishlist/1').json() == []
    assert client.delete('/api/cart').json() == []


def test_csrf_and_admin_permissions(setup):
    client, factory, *_ = setup
    signin(client, factory)
    assert client.get('/api/admin/products').status_code == 403
    assert client.put('/api/cart/1', json={'quantity': 1}, headers={'origin': 'https://evil.example'}).status_code == 403
    signin(client, factory, 2)
    assert client.get('/api/admin/products').status_code == 200
    body = dict(name='New jacket', category='Jackets', brand='Clothify', price_paise=90000, image='https://example.com/jacket.jpg', stock=4)
    created = client.post('/api/admin/products', json=body)
    assert created.status_code == 201
    pid = created.json()['id']
    assert client.put(f'/api/admin/products/{pid}', json={**body, 'stock': 10}).json()['stock'] == 10
    assert client.delete(f'/api/admin/products/{pid}').status_code == 200
    assert client.get(f'/api/products/{pid}').status_code == 404
    assert client.post('/api/admin/products', json={**body, 'image': 'javascript:alert(1)'}).status_code == 422


def test_checkout_server_total_stock_and_idempotency(setup, monkeypatch):
    o = checkout(setup, monkeypatch)
    client, factory, *_ = setup
    assert o['amount_paise'] == 100000
    body = {'shipping_address': ADDRESS, 'checkout_key': 'checkout-test-key-1234'}
    assert client.post('/api/orders', json=body).json()['id'] == o['id']
    assert client.post('/api/orders', json={**body, 'checkout_key': 'different-checkout-key'}).status_code == 409
    with factory() as db:
        assert db.get(Product, 1).stock == 3
        assert len(db.scalars(select(Order)).all()) == 1
    signin(client, factory, 3)
    assert client.get(f"/api/orders/{o['id']}").status_code == 404
    assert client.get(f"/api/orders/{o['id']}/payment").status_code == 404


def test_checkout_provider_failure_rolls_back_stock(setup, monkeypatch):
    client, factory, *_ = setup
    signin(client, factory)
    client.put('/api/cart/1', json={'quantity': 2})
    from fastapi import HTTPException
    def failed(*args): raise HTTPException(502, 'Provider offline')
    monkeypatch.setattr(payments, 'provider', failed)
    assert client.post('/api/orders', json={'shipping_address': ADDRESS, 'checkout_key': 'checkout-failure-key'}).status_code == 502
    with factory() as db:
        assert db.get(Product, 1).stock == 5
        assert db.scalars(select(Order)).all() == []


def test_forged_and_uncaptured_payment_rejected(setup, monkeypatch):
    o = checkout(setup, monkeypatch)
    client, *_ = setup
    path = f"/api/orders/{o['id']}/verify"
    assert client.post(path, json={'razorpay_payment_id': 'pay_test_1', 'razorpay_signature': 'a'*64}).status_code == 400
    monkeypatch.setattr(payments, 'provider', lambda *a: {**provider_mock('GET', 'payments/pay_test_1'), 'status': 'authorized'})
    assert client.post(path, json={'razorpay_payment_id': 'pay_test_1', 'razorpay_signature': signature()}).status_code == 409
    assert client.get(f"/api/orders/{o['id']}").json()['status'] == 'pending_payment'


def test_payment_confirmation_repeat_and_admin_tracking(setup, monkeypatch):
    o = checkout(setup, monkeypatch)
    client, factory, *_ = setup
    body = {'razorpay_payment_id': 'pay_test_1', 'razorpay_signature': signature()}
    for _ in range(2):
        response = client.post(f"/api/orders/{o['id']}/verify", json=body)
        assert response.status_code == 200
        assert response.json()['status'] == 'confirmed'
    assert client.get('/api/cart').json() == []
    with factory() as db: assert db.get(Product, 1).stock == 3
    signin(client, factory, 2)
    path = f"/api/admin/orders/{o['id']}"
    assert client.patch(path, json={'status': 'delivered'}).status_code == 409
    assert client.patch(path, json={'status': 'shipped'}).status_code == 422
    assert client.patch(path, json={'status': 'shipped', 'tracking_number': 'TRACK123'}).status_code == 200
    assert client.patch(path, json={'status': 'confirmed'}).status_code == 409
    assert client.patch(path, json={'status': 'delivered', 'tracking_number': 'TRACK123'}).json()['status'] == 'delivered'


def test_admin_cannot_mark_unpaid_order_confirmed(setup, monkeypatch):
    o = checkout(setup, monkeypatch)
    client, factory, *_ = setup
    signin(client, factory, 2)
    assert client.patch(f"/api/admin/orders/{o['id']}", json={'status': 'confirmed'}).status_code == 409


def test_signed_webhook_replay_and_bad_signature(setup, monkeypatch):
    o = checkout(setup, monkeypatch)
    client, *_ = setup
    raw = json.dumps({'event': 'payment.captured', 'payload': {'payment': {'entity': {'id': 'pay_test_1', 'order_id': 'order_provider_1'}}}}).encode()
    sig = hmac.new(b'test-webhook-secret', raw, hashlib.sha256).hexdigest()
    assert client.post('/api/payments/webhook', content=raw, headers={'x-razorpay-signature': 'bad'}).status_code == 400
    for _ in range(2):
        assert client.post('/api/payments/webhook', content=raw, headers={'x-razorpay-signature': sig}).status_code == 200
    assert client.get(f"/api/orders/{o['id']}").json()['status'] == 'confirmed'
    assert client.get('/api/cart').json() == []


def test_combined_clothing_brand_audience_and_offer_filters(setup):
    client, *_ = setup
    response = client.get("/api/products", params={'brand': "Levi's", 'category': 'Jeans', 'audience': 'Men'})
    assert response.json()['total'] == 0  # A shirt must never appear under Jeans.
    response = client.get('/api/products', params={'brand': "Levi's", 'category': 'Shirts', 'audience': 'Men', 'on_sale': 'true'})
    assert response.json()['total'] == 1
    product = response.json()['items'][0]
    assert product['brand'] == "Levi's"
    assert product['discount_percent'] == 50
    assert product['mrp_paise'] == 100000
    assert client.get('/api/products?audience=Kids').json()['total'] == 0
    assert client.get('/api/products?sort=price_desc').json()['items'][0]['id'] == 2
    assert client.get('/api/products?sort=discount_desc').json()['items'][0]['id'] == 1
    facets = client.get('/api/catalog/filters').json()
    assert set(facets['brands']) == {"Levi's", 'ONLY'}
    assert 'Jeans' in facets['category_options']
    assert 'Shoes' not in facets['category_options']


def test_admin_rejects_non_clothing_and_fake_discounts(setup):
    client, factory, *_ = setup
    signin(client, factory, 2)
    body = dict(name='Demo shirt', brand='Clothify', audience='Men', category='Shirts',
        price_paise=50000, mrp_paise=40000, image='/products/ml2.jpg', stock=4)
    assert client.post('/api/admin/products', json=body).status_code == 422
    assert client.post('/api/admin/products', json={**body, 'mrp_paise': 60000, 'category': 'Shoes'}).status_code == 422
    assert client.post('/api/admin/products', json={**body, 'mrp_paise': 60000, 'brand': ''}).status_code == 422


def test_demo_inventory_cannot_charge_live_payments(setup, monkeypatch):
    client, factory, *_ = setup
    from app.config import settings
    with factory() as db:
        db.get(Product, 1).is_demo = True
        db.commit()
    signin(client, factory)
    client.put('/api/cart/1', json={'quantity': 1})
    monkeypatch.setattr(settings(), 'razorpay_key_id', 'rzp_live_forbidden')
    monkeypatch.setattr(payments, 'provider', lambda *a: pytest.fail('Demo product must not reach a live payment provider'))
    result = client.post('/api/orders', json={'shipping_address': ADDRESS, 'checkout_key': 'demo-live-payment-guard'})
    assert result.status_code == 503
    with factory() as db:
        assert db.get(Product, 1).stock == 5
        assert db.scalars(select(Order)).all() == []


def test_demo_order_marker_is_persisted(setup, monkeypatch):
    client, factory, *_ = setup
    with factory() as db:
        db.get(Product, 1).is_demo = True
        db.commit()
    o = checkout(setup, monkeypatch)
    assert o['is_demo'] is True
    assert client.get('/api/orders').json()[0]['is_demo'] is True


def test_admin_product_search_and_pagination(setup):
    client,factory,_,_=setup
    assert client.get('/api/admin/products?page=1&limit=1').status_code==401
    signin(client,factory,2)
    first=client.get('/api/admin/products?page=1&limit=1').json()
    second=client.get('/api/admin/products?page=2&limit=1').json()
    assert first['total']==second['total']==2
    assert len(first['items'])==len(second['items'])==1
    assert first['items'][0]['id']!=second['items'][0]['id']
    assert client.get('/api/admin/products?page=1&q=ONLY').json()['total']==1
    assert client.get('/api/admin/products?page=1&q=%25').json()['total']==0
    assert client.get('/api/admin/products?page=0').status_code==422
    assert client.get('/api/admin/products?page=1&limit=1000').status_code==422
