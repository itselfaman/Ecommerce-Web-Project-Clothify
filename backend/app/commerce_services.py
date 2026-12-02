from sqlalchemy import select
from fastapi import HTTPException
from .config import settings
from .models import Product, ProductVariant, CartItem, User, Order


def lock_user(db, user):
    uid = user.id if hasattr(user, 'id') else user
    db.scalar(select(User).where(User.id == uid).with_for_update())


def find_product(db, pid, lock=False):
    query = select(Product).where(Product.id == pid)
    p = db.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)
    if not p or not p.active:
        raise HTTPException(404, 'Product not found.')
    return p


def owned_order(db, oid, user, lock=False):
    query = select(Order).where(Order.id == oid, Order.user_id == user.id)
    o = db.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)
    if not o:
        raise HTTPException(404, 'Order not found.')
    return o


def variant_data(v):
    return dict(id=v.id, product_id=v.product_id, size=v.size, color=v.color, sku=v.sku,
        price_paise=v.price_paise, mrp_paise=v.mrp_paise or v.price_paise, stock=v.stock,
        active=v.active, image=v.image, source_url=v.source_url)


def product_data(p, detail=False):
    variants = [v for v in p.variants if v.active]
    result = dict(id=p.id, name=p.name, description=p.description, category=p.category,
        price_paise=p.price_paise, price=p.price_paise / 100, image=p.image, stock=p.stock, active=p.active,
        brand=p.brand, audience=p.audience, mrp_paise=p.mrp_paise or p.price_paise,
        discount_percent=round(100 * (1 - p.price_paise / p.mrp_paise)) if p.mrp_paise and p.mrp_paise > p.price_paise else 0,
        is_demo=p.is_demo, source_url=p.source_url, price_variant=p.price_variant,
        price_checked_at=p.price_checked_at, available_sizes=p.available_sizes,
        requires_selection=len(variants) > 1, default_variant_id=variants[0].id if len(variants) == 1 else None)
    if detail:
        result.update(variants=[variant_data(v) for v in p.variants], gallery=p.gallery or [p.image], size_guide=p.size_guide)
    return result


def request_data(r):
    return dict(id=r.id, order_id=r.order_id, kind=r.kind, reason=r.reason, status=r.status,
        admin_note=r.admin_note, amount_paise=r.amount_paise, refund_status=r.refund_status,
        refund_id=r.refund_id, created_at=r.created_at, updated_at=r.updated_at)


def order_data(o):
    return dict(id=o.id, user_id=o.user_id, amount_paise=o.amount_paise,
        return_window_days=settings().return_window_days,
        subtotal_paise=o.subtotal_paise, shipping_paise=o.shipping_paise, status=o.status,
        address=o.address, shipping_address=o.shipping_address, delivery_window=o.delivery_window,
        is_demo=o.is_demo, created_at=o.created_at, delivered_at=o.delivered_at,
        tracking_number=o.tracking_number, razorpay_order_id=o.razorpay_order_id, payment_id=o.payment_id,
        requests=[request_data(r) for r in o.requests],
        items=[dict(id=i.id, product_id=i.product_id, variant_id=i.variant_id, size=i.size, color=i.color,
            name=i.name, image=i.image, price_paise=i.price_paise, quantity=i.quantity) for i in o.items])


def sync_product(db, p):
    db.flush()
    variants = db.scalars(select(ProductVariant).where(ProductVariant.product_id == p.id).execution_options(populate_existing=True)).all()
    active = [v for v in variants if v.active]
    p.stock = sum(v.stock for v in active)
    priced = [v for v in active if v.stock > 0] or active
    if priced:
        v = min(priced, key=lambda v: v.price_paise)
        p.price_paise, p.mrp_paise = v.price_paise, v.mrp_paise
        p.price_variant = f'{v.size} / {v.color}'
        if v.source_url:
            p.source_url = v.source_url
    return p


def ensure_default_variant(db, p):
    variants = db.scalars(select(ProductVariant).where(ProductVariant.product_id == p.id, ProductVariant.active.is_(True))).all()
    if not variants:
        v = ProductVariant(product_id=p.id, size='One Size', color='As pictured', stock=p.stock,
            price_paise=p.price_paise, mrp_paise=p.mrp_paise, image=p.image)
        db.add(v); db.flush()
        return v
    if len(variants) != 1:
        raise HTTPException(422, 'Choose a size and colour on the product page.')
    return variants[0]


def cart_data(db, user):
    items = db.scalars(select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.id)).all()
    result = []
    for i in items:
        v = i.variant
        row = product_data(i.product)
        row.update(cart_item_id=i.id, variant_id=v.id, size=v.size, color=v.color,
            amount=i.quantity, stock=v.stock, variant_active=v.active,
            image=v.image or i.product.image, price_paise=v.price_paise,
            price=v.price_paise/100, mrp_paise=v.mrp_paise or v.price_paise)
        result.append(row)
    return result


def set_cart_variant(db, user, vid, quantity):
    lock_user(db, user)
    variant = db.get(ProductVariant, vid)
    if not variant:
        raise HTTPException(404, 'Variant not found.')
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.variant_id == vid))
    if quantity == 0:
        if item: db.delete(item)
    else:
        p = find_product(db, variant.product_id)
        if not variant.active or variant.stock < quantity:
            raise HTTPException(409, 'This size/colour is unavailable in the requested quantity.')
        if item: item.quantity = quantity
        else: db.add(CartItem(user_id=user.id, product_id=p.id, variant_id=vid, quantity=quantity))
    db.commit()
    return cart_data(db, user)
