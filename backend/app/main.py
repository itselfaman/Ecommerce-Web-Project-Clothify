import hashlib
import hmac
import json
from uuid import uuid4
from typing import Literal
from .catalog import CATEGORIES, AUDIENCES
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from datetime import datetime, timezone
from redis.exceptions import RedisError
from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from .config import settings
from .db import get_db
from .models import Address, CartItem, Order, OrderItem, OrderRequest, Product, ProductVariant, User, WishlistItem
from .schemas import CheckoutInput, EmailInput, OTPInput, PasswordLoginInput, PaymentInput, ProductInput, QuantityInput, StatusInput
from .security import admin_user, current_user, get_redis, send_otp, session_token, verify_otp, hash_password, check_password, limit_password_login
from . import payments
from .commerce_services import product_data, order_data, lock_user, find_product, owned_order, cart_data, ensure_default_variant, set_cart_variant, sync_product
from .workflow import mark_paid, reconcile_refund
from .shipping import quote_delivery
from .commerce_routes import router as commerce_router

app = FastAPI(title='Clothify API', version='1.0.0')
app.add_middleware(CORSMiddleware, allow_origins=settings().origins,
    allow_credentials=True, allow_methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE'],
    allow_headers=['Content-Type'])


@app.middleware('http')
async def csrf_protection(request: Request, call_next):
    if request.method == 'POST' and request.url.path.startswith('/api/reviews/') and request.url.path.endswith('/photos'):
        length = request.headers.get('content-length', '')
        if not length.isdigit(): return JSONResponse({'detail':'Photo upload requires a bounded content length.'}, status_code=411)
        if int(length) > 6000000: return JSONResponse({'detail':'Photo upload is too large.'}, status_code=413)
    if request.method in {'POST', 'PUT', 'PATCH', 'DELETE'} and request.url.path != '/api/payments/webhook':
        if request.headers.get('origin') not in settings().origins:
            return JSONResponse({'detail': 'Untrusted request origin.'}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'private, no-store'
    return response


def user_data(user):
    return dict(id=user.id, email=user.email, name=user.name, role=user.role)



@app.get('/api/health')
def health(db: Session = Depends(get_db), cache=Depends(get_redis)):
    try:
        db.execute(text('SELECT 1'))
        cache.ping()
    except (SQLAlchemyError, RedisError):
        raise HTTPException(503, 'Database or Redis unavailable.')
    return {'status': 'ok'}


@app.post('/api/auth/request-otp')
def request_otp(body: EmailInput, request: Request, cache=Depends(get_redis)):
    send_otp(str(body.email).lower(), request.client.host if request.client else 'unknown', cache)
    local_inbox = settings().email_provider == 'smtp' and settings().smtp_host.lower() in {'mailpit', 'localhost', '127.0.0.1'} and settings().smtp_port == 1025
    if local_inbox:
        return {'delivery': 'local', 'message': 'Local testing: your OTP is in the test inbox, not your personal email inbox. Gmail delivery is not configured. The code expires in 5 minutes.'}
    return {'delivery': 'email', 'message': 'Verification email submitted. Check your inbox and spam folder. The code expires in 5 minutes.'}


@app.post('/api/auth/verify-otp')
def login(body: OTPInput, response: Response, db: Session = Depends(get_db), cache=Depends(get_redis)):
    email = str(body.email).lower()
    verify_otp(email, body.otp, cache)
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    if not user:
        if not body.password:
            raise HTTPException(422, 'Set a password of 12 to 128 characters to finish registration.')
        user = User(email=email, name=body.name.strip() or email.split('@')[0], role='user', password_hash=hash_password(body.password))
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            user = db.scalar(select(User).where(User.email == email))
            raise HTTPException(409, 'Account already exists. Request a fresh email code to sign in.')
    elif body.password is not None:
        user.password_hash = hash_password(body.password)
        user.session_version += 1
        db.commit()
    response.set_cookie('clothify_session', session_token(user), httponly=True,
        secure=settings().cookie_secure, samesite='lax', max_age=604800, path='/')
    return user_data(user)


@app.post('/api/auth/login')
def password_login(body: PasswordLoginInput, request: Request, response: Response,
                   db: Session = Depends(get_db), cache=Depends(get_redis)):
    email = str(body.email).lower()
    limit_password_login(email, request.client.host if request.client else 'unknown', cache)
    user = db.scalar(select(User).where(User.email == email))
    if not check_password(body.password, user.password_hash if user else None):
        raise HTTPException(401, 'Email or password is incorrect. You can set or reset your password using email OTP.')
    response.set_cookie('clothify_session', session_token(user), httponly=True,
        secure=settings().cookie_secure, samesite='lax', max_age=604800, path='/')
    return user_data(user)


@app.get('/api/auth/me')
def me(user=Depends(current_user)):
    return user_data(user)


@app.post('/api/auth/logout')
def logout(response: Response):
    response.delete_cookie('clothify_session', path='/', secure=settings().cookie_secure, httponly=True, samesite='lax')
    return {'message': 'Signed out.'}


@app.get('/api/products')
def products(q: str = Query('', max_length=120), category: str = Query('', max_length=60),
    brand: str = Query('', max_length=100), audience: str = Query('', max_length=10),
    on_sale: bool = False, sort: Literal['featured', 'price_asc', 'price_desc', 'discount_desc'] = 'featured',
    min_price: int = Query(0, ge=0), max_price: int | None = Query(None, ge=0),
    page: int = Query(1, ge=1), limit: int = Query(12, ge=1, le=100), db: Session = Depends(get_db)):
    if max_price is not None and min_price > max_price:
        raise HTTPException(422, 'Minimum price must not exceed maximum price.')
    query = select(Product).where(Product.active.is_(True), Product.brand != '')
    if q.strip():
        escaped = q.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        pattern = f'%{escaped}%'
        query = query.where(or_(Product.name.ilike(pattern, escape='\\'), Product.description.ilike(pattern, escape='\\')))
    if category:
        query = query.where(func.lower(Product.category) == category.lower())
    if brand:
        query = query.where(func.lower(Product.brand) == brand.lower())
    if audience:
        query = query.where(func.lower(Product.audience) == audience.lower())
    if on_sale:
        query = query.where(Product.mrp_paise > Product.price_paise)
    query = query.where(Product.price_paise >= min_price)
    if max_price is not None:
        query = query.where(Product.price_paise <= max_price)
    count = db.scalar(select(func.count()).select_from(query.subquery()))
    ordering = {'featured': Product.id.asc(), 'price_asc': Product.price_paise.asc(),
        'price_desc': Product.price_paise.desc(),
        'discount_desc': (1 - Product.price_paise * 1.0 / func.coalesce(Product.mrp_paise, Product.price_paise)).desc()}
    items = db.scalars(query.order_by(ordering[sort], Product.id).offset((page-1)*limit).limit(limit)).all()
    return {'items': [product_data(p) for p in items], 'total': count, 'page': page, 'limit': limit}


@app.get('/api/categories')
def categories(db: Session = Depends(get_db)):
    return db.scalars(select(Product.category).where(Product.active.is_(True), Product.brand != '').distinct().order_by(Product.category)).all()


@app.get('/api/catalog/filters')
def catalog_filters(db: Session = Depends(get_db)):
    active = [Product.active.is_(True), Product.brand != '']
    return {'brands': db.scalars(select(Product.brand).where(*active).distinct().order_by(Product.brand)).all(),
        'categories': db.scalars(select(Product.category).where(*active).distinct().order_by(Product.category)).all(),
        'audiences': list(AUDIENCES), 'category_options': list(CATEGORIES)}


@app.get('/api/products/{pid}')
def product(pid: int, db: Session = Depends(get_db)):
    return product_data(find_product(db, pid), detail=True)


@app.get('/api/cart')
def cart(user=Depends(current_user), db: Session = Depends(get_db)):
    return cart_data(db, user)


@app.put('/api/cart/{pid}')
def update_cart(pid: int, body: QuantityInput, user=Depends(current_user), db: Session = Depends(get_db)):
    lock_user(db, user)
    p = find_product(db, pid)
    variant = ensure_default_variant(db, p)
    return set_cart_variant(db, user, variant.id, body.quantity)


@app.delete('/api/cart')
def clear_cart(user=Depends(current_user), db: Session = Depends(get_db)):
    lock_user(db, user)
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    db.commit()
    return []


@app.get('/api/wishlist')
def wishlist(user=Depends(current_user), db: Session = Depends(get_db)):
    items = db.scalars(select(WishlistItem).where(WishlistItem.user_id == user.id)).all()
    return [product_data(i.product) for i in items]


@app.put('/api/wishlist/{pid}')
def save_wishlist(pid: int, user=Depends(current_user), db: Session = Depends(get_db)):
    lock_user(db, user)
    find_product(db, pid)
    item = db.scalar(select(WishlistItem).where(WishlistItem.user_id == user.id, WishlistItem.product_id == pid))
    if not item:
        db.add(WishlistItem(user_id=user.id, product_id=pid))
    db.commit()
    return wishlist(user, db)


@app.delete('/api/wishlist/{pid}')
def remove_wishlist(pid: int, user=Depends(current_user), db: Session = Depends(get_db)):
    lock_user(db, user)
    db.execute(delete(WishlistItem).where(WishlistItem.user_id == user.id, WishlistItem.product_id == pid))
    db.commit()
    return wishlist(user, db)


@app.post('/api/orders', status_code=201)
def create_order(body: CheckoutInput, user=Depends(current_user), db: Session = Depends(get_db), cache=Depends(get_redis)):
    lock_user(db, user)
    existing = db.scalar(select(Order).where(Order.user_id == user.id, Order.checkout_key == body.checkout_key))
    if existing:
        return order_data(existing)
    # One pending checkout per user avoids duplicate reservations after page reloads.
    pending = db.scalar(select(Order).where(Order.user_id == user.id, Order.status == 'pending_payment'))
    if pending:
        raise HTTPException(409, 'You have an unpaid order. Complete it from My orders before starting another checkout.')
    items = db.scalars(select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.product_id)).all()
    if not items:
        raise HTTPException(400, 'Your cart is empty.')
    if any(item.product.is_demo for item in items) and not settings().razorpay_key_id.startswith('rzp_test_'):
        raise HTTPException(503, 'Online payments are not available yet. Please try again later.')
    if body.address_id:
        saved = db.scalar(select(Address).where(Address.id == body.address_id, Address.user_id == user.id))
        if not saved: raise HTTPException(404, 'Saved address not found.')
        shipping = {key: getattr(saved, key) for key in ['name', 'phone', 'line1', 'line2', 'city', 'state', 'pincode']}
    else:
        shipping = body.shipping_address.model_dump(exclude={'is_default', 'label'})
    # Server validation is repeated at checkout; a browser delivery result is not trusted.
    delivery = quote_delivery(shipping['pincode'], 0, cache)
    if not delivery['serviceable']: raise HTTPException(422, 'This PIN code is outside the configured service area.')
    if shipping['state'].casefold() != delivery['state'].casefold():
        raise HTTPException(422, 'The address state does not match the PIN code.')
    shipping['state'] = delivery['state']
    address_text = ', '.join(str(shipping[k]) for k in ['name', 'line1', 'line2', 'city', 'state', 'pincode', 'phone'] if shipping[k])
    order = Order(id=str(uuid4()), user_id=user.id, checkout_key=body.checkout_key,
        address=address_text, shipping_address=shipping, amount_paise=0,
        is_demo=any(item.product.is_demo for item in items))
    for item in sorted(items, key=lambda i: (i.product_id, i.variant_id)):
        p = find_product(db, item.product_id, lock=True)
        variant = db.scalar(select(ProductVariant).where(ProductVariant.id == item.variant_id).with_for_update().execution_options(populate_existing=True))
        if not variant or not variant.active or variant.stock < item.quantity:
            raise HTTPException(409, f'{p.name}: the selected size/colour has insufficient stock.')
        variant.stock -= item.quantity
        order.items.append(OrderItem(product_id=p.id, variant_id=variant.id, cart_item_id=item.id,
            size=variant.size, color=variant.color, name=p.name, image=variant.image or p.image,
            price_paise=variant.price_paise, quantity=item.quantity))
        order.amount_paise += variant.price_paise * item.quantity
        sync_product(db, p)
    order.subtotal_paise = order.amount_paise
    delivery = quote_delivery(shipping['pincode'], order.subtotal_paise, cache)
    order.shipping_paise = delivery['shipping_paise']
    order.delivery_window = delivery
    order.amount_paise += order.shipping_paise
    provider_order = payments.provider('POST', 'orders', {'amount': order.amount_paise, 'currency': 'INR', 'receipt': order.id})
    order.razorpay_order_id = provider_order['id']
    db.add(order)
    db.commit()
    return order_data(order)


@app.get('/api/orders')
def orders(user=Depends(current_user), db: Session = Depends(get_db)):
    return [order_data(o) for o in db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc()))]


@app.get('/api/orders/{oid}')
def order_detail(oid: str, user=Depends(current_user), db: Session = Depends(get_db)):
    return order_data(owned_order(db, oid, user))


@app.get('/api/orders/{oid}/payment')
def payment_options(oid: str, user=Depends(current_user), db: Session = Depends(get_db)):
    o = owned_order(db, oid, user)
    if o.status != 'pending_payment':
        raise HTTPException(409, 'This order is no longer awaiting payment.')
    if any(r.kind == 'cancellation' and r.status == 'requested' for r in o.requests):
        raise HTTPException(409, 'A cancellation request is pending for this order.')
    if o.is_demo and not settings().razorpay_key_id.startswith('rzp_test_'):
        raise HTTPException(503, 'Online payments are not available yet. Please try again later.')
    return {'key': settings().razorpay_key_id, 'order_id': o.razorpay_order_id,
        'amount': o.amount_paise, 'currency': 'INR', 'email': user.email}



@app.post('/api/orders/{oid}/verify')
def verify_payment(oid: str, body: PaymentInput, user=Depends(current_user), db: Session = Depends(get_db)):
    lock_user(db, user)
    o = owned_order(db, oid, user, lock=True)
    payments.verify_signature(o.razorpay_order_id, body.razorpay_payment_id, body.razorpay_signature)
    payments.captured_payment(o, body.razorpay_payment_id)
    mark_paid(db, o, body.razorpay_payment_id)
    return order_data(o)


@app.post('/api/payments/webhook')
async def webhook(request: Request, db: Session = Depends(get_db)):
    secret = settings().razorpay_webhook_secret
    if not secret:
        raise HTTPException(503, 'Webhook not configured.')
    raw = await request.body()
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, request.headers.get('x-razorpay-signature', '')):
        raise HTTPException(400, 'Invalid webhook signature.')
    try:
        event = json.loads(raw)
        if event.get('event') in {'refund.processed', 'refund.failed'}:
            reconcile_refund(db, event['payload']['refund']['entity'])
            return {'received': True}
        if event.get('event') != 'payment.captured':
            return {'received': True}
        entity = event['payload']['payment']['entity']
        provider_id, payment_id = entity['order_id'], entity['id']
    except (ValueError, KeyError, TypeError):
        raise HTTPException(400, 'Invalid webhook payload.')
    # Same lock order as checkout/verification prevents deadlocks.
    user_id = db.scalar(select(Order.user_id).where(Order.razorpay_order_id == provider_id))
    if user_id is None:
        raise HTTPException(404, 'Order not found; retry this webhook.')
    db.scalar(select(User).where(User.id == user_id).with_for_update())
    o = db.scalar(select(Order).where(Order.razorpay_order_id == provider_id).with_for_update())
    payments.captured_payment(o, payment_id)
    mark_paid(db, o, payment_id)
    return {'received': True}


@app.get('/api/admin/products')
def admin_products(page: int | None = Query(None, ge=1), limit: int = Query(40, ge=1, le=100),
                   q: str = Query('', max_length=120), user=Depends(admin_user), db: Session = Depends(get_db)):
    query = select(Product)
    if q.strip():
        escaped = q.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        pattern = f'%{escaped}%'
        query = query.where(or_(Product.name.ilike(pattern, escape='\\'), Product.brand.ilike(pattern, escape='\\'), Product.category.ilike(pattern, escape='\\')))
    if page is None:
        return [product_data(p, detail=True) for p in db.scalars(query.order_by(Product.id))]
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(Product.id).offset((page-1)*limit).limit(limit))
    return {'items': [product_data(p, detail=True) for p in rows], 'total': total, 'page': page, 'limit': limit}


@app.post('/api/admin/products', status_code=201)
def add_product(body: ProductInput, user=Depends(admin_user), db: Session = Depends(get_db)):
    p = Product(**body.model_dump())
    db.add(p); db.flush()
    ensure_default_variant(db, p)
    db.commit()
    return product_data(p, detail=True)


@app.put('/api/admin/products/{pid}')
def edit_product(pid: int, body: ProductInput, user=Depends(admin_user), db: Session = Depends(get_db)):
    p = db.scalar(select(Product).where(Product.id == pid).with_for_update())
    if not p:
        raise HTTPException(404, 'Product not found.')
    variants = db.scalars(select(ProductVariant).where(ProductVariant.product_id == pid)).all()
    if len(variants) > 1 and (body.stock != p.stock or body.price_paise != p.price_paise or body.mrp_paise != p.mrp_paise):
        raise HTTPException(422, 'Edit price and stock on each size/colour variant.')
    if len(variants) == 1:
        variants[0].stock = body.stock
        variants[0].price_paise = body.price_paise
        variants[0].mrp_paise = body.mrp_paise
    # Manual edits must not retain a claim that the edited price was verified at the source.
    if p.source_key and (body.price_paise != p.price_paise or body.mrp_paise != p.mrp_paise):
        p.price_checked_at = None
    for key, value in body.model_dump().items():
        setattr(p, key, value)
    db.commit()
    return product_data(p)


@app.delete('/api/admin/products/{pid}')
def archive_product(pid: int, user=Depends(admin_user), db: Session = Depends(get_db)):
    p = db.scalar(select(Product).where(Product.id == pid).with_for_update())
    if not p:
        raise HTTPException(404, 'Product not found.')
    p.active = False
    db.commit()
    return {'message': 'Product archived.'}


@app.get('/api/admin/orders')
def admin_orders(user=Depends(admin_user), db: Session = Depends(get_db)):
    return [order_data(o) for o in db.scalars(select(Order).order_by(Order.created_at.desc()))]


@app.patch('/api/admin/orders/{oid}')
def update_order(oid: str, body: StatusInput, user=Depends(admin_user), db: Session = Depends(get_db)):
    owner_id = db.scalar(select(Order.user_id).where(Order.id == oid))
    if owner_id is not None: lock_user(db, owner_id)
    o = db.scalar(select(Order).where(Order.id == oid).with_for_update().execution_options(populate_existing=True))
    if not o:
        raise HTTPException(404, 'Order not found.')
    allowed = {'confirmed': {'confirmed', 'shipped'}, 'shipped': {'shipped', 'delivered'}, 'delivered': {'delivered'}}
    if body.status not in allowed.get(o.status, set()):
        raise HTTPException(409, 'Invalid order status transition. Payment confirmation is required first.')
    if body.status == 'shipped' and not body.tracking_number.strip():
        raise HTTPException(422, 'Enter a tracking number before shipping.')
    if any(r.status == 'requested' for r in o.requests):
        raise HTTPException(409, 'Decide the pending cancellation/return request before changing fulfillment.')
    if body.status == 'delivered' and not o.delivered_at:
        o.delivered_at = datetime.now(timezone.utc)
    o.status = body.status
    if body.tracking_number.strip():
        o.tracking_number = body.tracking_number.strip()
    db.commit()
    return order_data(o)


app.include_router(commerce_router)
Path(settings().upload_dir).mkdir(parents=True, exist_ok=True)
app.mount('/api/media', StaticFiles(directory=settings().upload_dir), name='review-media')
