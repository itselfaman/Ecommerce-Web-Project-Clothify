"""Opt-in PostgreSQL concurrency test; uses a disposable, uniquely named schema."""
import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
from app.db import Base, get_db
from app.main import app
from app.models import CartItem, Order, Product, ProductVariant, User
from app.security import session_token
from app import payments


@pytest.mark.skipif(not os.getenv('TEST_POSTGRES_URL'), reason='Opt-in real PostgreSQL test')
def test_last_item_cannot_be_reserved_twice(monkeypatch):
    url = os.environ['TEST_POSTGRES_URL']
    schema = f'clothify_test_{uuid4().hex}'
    control = create_engine(url, connect_args={'connect_timeout': 5})
    with control.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA {schema}'))
    engine = create_engine(url, connect_args={'options': f'-csearch_path={schema}', 'connect_timeout': 5})
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        Base.metadata.create_all(engine)
        with factory() as db:
            users = [User(email=f'qa{i}@example.com', name='QA', role='user') for i in range(2)]
            p = Product(name='Last shirt', description='Concurrency test', category='Shirts', brand='Clothify', price_paise=50000, image='/products/ml2.jpg', stock=1)
            db.add_all([*users, p]); db.flush()
            tokens = [session_token(u) for u in users]
            v = ProductVariant(product_id=p.id, size='M', color='Blue', stock=1, price_paise=50000)
            db.add(v); db.flush()
            db.add_all([CartItem(user_id=u.id, product_id=p.id, variant_id=v.id, quantity=1) for u in users]); db.commit()
        def override():
            with factory() as db: yield db
        app.dependency_overrides[get_db] = override
        monkeypatch.setattr(payments, 'provider', lambda *a: {'id': 'order_' + uuid4().hex})
        monkeypatch.setattr('app.shipping.lookup_pin', lambda pin, cache: {'pincode': pin, 'district': 'Central Delhi', 'state': 'Delhi', 'postal_verified': True, 'post_offices': ['Test office']})
        def buy(token):
            with TestClient(app, headers={'origin': 'http://localhost:5173'}) as client:
                client.cookies.set('clothify_session', token)
                return client.post('/api/orders', json={'shipping_address': dict(name='QA Customer', phone='9000000000', line1='123 Synthetic Street', city='New Delhi', state='Delhi', pincode='110001'), 'checkout_key': str(uuid4())}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(buy, tokens))
        assert sorted(statuses) == [201, 409]
        with factory() as db:
            assert db.scalar(select(Product)).stock == 0
            assert len(db.scalars(select(Order)).all()) == 1
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
        with control.begin() as conn:
            conn.execute(text(f'DROP SCHEMA {schema} CASCADE'))
        control.dispose()
