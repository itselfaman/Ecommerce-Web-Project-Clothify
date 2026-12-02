"""Opt-in smoke test against LOCAL Compose services, including Mailpit OTP delivery.
Run from repository root: python backend/tests/smoke_live.py
Only synthetic test accounts are used; no real emails or payments are sent.
"""
import re
from pathlib import Path
from contextlib import closing
from uuid import uuid4
import httpx

API = 'http://localhost:18000/api'
MAIL = 'http://localhost:8025/api/v1'
ORIGIN = {'origin': 'http://localhost:5173'}


def login(email):
    client = httpx.Client(base_url=API, headers=ORIGIN, timeout=15)
    response = client.post('/auth/request-otp', json={'email': email})
    response.raise_for_status()
    mailbox = httpx.get(f'{MAIL}/messages', timeout=10).json()
    message = next(m for m in mailbox['messages'] if any(t['Address'] == email for t in m['To']))
    content = httpx.get(f"{MAIL}/message/{message['ID']}", timeout=10).json()
    code = re.search(r'\b\d{6}\b', content['Text'])[0]
    response = client.post('/auth/verify-otp', json={'email': email, 'otp': code, **({'password': 'Synthetic smoke passphrase 123!'} if email.endswith('@example.com') else {})})
    response.raise_for_status()
    return client


def main():
    assert httpx.get(f'{API}/health').json()['status'] == 'ok'
    assert httpx.get('http://localhost:5173').status_code == 200
    products = httpx.get(f'{API}/products?audience=Men&max_price=500000').json()
    assert products['total'] > 0
    product = products['items'][0]
    detail = httpx.get(f"{API}/products/{product['id']}").json()
    variant = next(v for v in detail['variants'] if v['active'] and v['stock'] >= 2)
    email = f'qa-{uuid4().hex[:8]}@example.com'
    with closing(login(email)) as client:
        assert client.get('/auth/me').json()['role'] == 'user'
        assert client.get('/admin/products').status_code == 403
        assert client.put(f"/cart/variants/{variant['id']}", json={'quantity': 2}).json()[0]['amount'] == 2
        assert len(client.put(f"/wishlist/{product['id']}").json()) == 1
        # A fresh HTTP session with the same signed cookie must see persisted data.
        with httpx.Client(base_url=API, cookies=client.cookies, timeout=10) as other:
            assert other.get('/cart').json()[0]['amount'] == 2
            assert len(other.get('/wishlist').json()) == 1
        # Unconfigured Razorpay must fail without reserving stock or creating an order.
        address = client.post('/addresses', json={'name':'Synthetic QA','phone':'9000000000','line1':'123 Synthetic Test Street','city':'New Delhi','state':'Delhi','pincode':'110001'}); address.raise_for_status()
        delivery = client.get('/delivery/110001?subtotal_paise=100000'); delivery.raise_for_status(); assert delivery.json()['postal_verified'] and not delivery.json()['carrier_verified']
        result = client.post('/orders', json={'address_id':address.json()['id'], 'checkout_key': str(uuid4())})
        assert result.status_code == 503, result.text
        assert client.get('/orders').json() == []
        assert httpx.get(f"{API}/products/{product['id']}").json()['stock'] == product['stock']
        client.delete(f"/addresses/{address.json()['id']}").raise_for_status()
        client.delete('/cart').raise_for_status()
        client.delete(f"/wishlist/{product['id']}").raise_for_status()
        client.post('/auth/logout').raise_for_status()
        assert client.get('/auth/me').status_code == 401
    # The configured development admin is seeded and still requires a real Redis OTP.
    config = dict(line.split('=', 1) for line in (Path(__file__).resolve().parents[1] / '.env').read_text(encoding='utf-8').splitlines() if '=' in line and not line.startswith('#'))
    admin_email = config['ADMIN_EMAILS'].split(',')[0].strip()
    with closing(login(admin_email)) as admin:
        assert admin.get('/auth/me').json()['role'] == 'admin'
        assert admin.get('/admin/products').status_code == 200
        assert admin.get('/admin/orders').status_code == 200
        assert admin.get('/admin/dashboard').status_code == 200
        assert admin.get('/admin/requests').status_code == 200
        assert admin.get('/admin/reviews').status_code == 200
    print('PASS: PostgreSQL + Redis health, storefront, search, Mailpit OTP, sessions, persistent variant cart/wishlist, saved addresses, PIN lookup, admin dashboard, and unconfigured-payment rollback.')


if __name__ == '__main__':
    main()
