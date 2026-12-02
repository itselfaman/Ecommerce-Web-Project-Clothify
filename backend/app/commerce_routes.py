from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload
from .config import settings
from .db import get_db
from .models import Address, CartItem, Order, OrderItem, OrderRequest, Product, ProductVariant, Review
from .schemas import AddressInput, GalleryInput, OrderRequestInput, QuantityInput, RequestDecisionInput, ReviewInput, ReviewVisibilityInput, SizeGuideInput, VariantInput
from .security import admin_user, current_user, get_redis
from .commerce_services import find_product, lock_user, order_data, owned_order, product_data, request_data, set_cart_variant, sync_product, variant_data
from .shipping import lookup_pin, quote_delivery
from .workflow import mark_paid, process_refund, release_stock
from . import payments
from .media import save_photo, delete_photo

router = APIRouter(prefix='/api')


def address_data(a):
    return {key: getattr(a, key) for key in ['id', 'name', 'phone', 'line1', 'line2', 'city', 'state', 'pincode', 'label', 'is_default']}


@router.get('/delivery/{pin}')
def delivery(pin: str, subtotal_paise: int = Query(0, ge=0), cache=Depends(get_redis)):
    return quote_delivery(pin, subtotal_paise, cache)


@router.get('/addresses')
def addresses(user=Depends(current_user), db: Session = Depends(get_db)):
    return [address_data(a) for a in db.scalars(select(Address).where(Address.user_id == user.id).order_by(Address.is_default.desc(), Address.id))]


def validated_address(body, cache):
    values = body.model_dump()
    postal = lookup_pin(values['pincode'], cache)
    if postal['state'].casefold() != values['state'].casefold():
        raise HTTPException(422, 'State does not match the PIN code. Check the PIN and choose its state.')
    values['state'] = postal['state']
    return values


@router.post('/addresses', status_code=201)
def add_address(body: AddressInput, user=Depends(current_user), db: Session = Depends(get_db), cache=Depends(get_redis)):
    values = validated_address(body, cache)
    lock_user(db, user)
    existing = db.scalars(select(Address).where(Address.user_id == user.id)).all()
    if len(existing) >= 10: raise HTTPException(409, 'You can save up to 10 addresses.')
    if not existing: values['is_default'] = True
    if values['is_default']:
        for address in existing: address.is_default = False
    address = Address(user_id=user.id, **values)
    db.add(address); db.commit()
    return address_data(address)


@router.put('/addresses/{aid}')
def edit_address(aid: int, body: AddressInput, user=Depends(current_user), db: Session = Depends(get_db), cache=Depends(get_redis)):
    values = validated_address(body, cache)
    lock_user(db, user)
    address = db.scalar(select(Address).where(Address.id == aid, Address.user_id == user.id))
    if not address: raise HTTPException(404, 'Address not found.')
    if values['is_default']:
        for other in db.scalars(select(Address).where(Address.user_id == user.id)): other.is_default = False
    for key, value in values.items(): setattr(address, key, value)
    db.commit()
    return address_data(address)


@router.delete('/addresses/{aid}')
def delete_address(aid: int, user=Depends(current_user), db: Session = Depends(get_db)):
    lock_user(db, user)
    address = db.scalar(select(Address).where(Address.id == aid, Address.user_id == user.id))
    if not address: raise HTTPException(404, 'Address not found.')
    was_default = address.is_default
    db.delete(address); db.flush()
    if was_default:
        first = db.scalar(select(Address).where(Address.user_id == user.id).order_by(Address.id))
        if first: first.is_default = True
    db.commit()
    return {'message': 'Address removed.'}


@router.put('/cart/variants/{vid}')
def update_variant_cart(vid: int, body: QuantityInput, user=Depends(current_user), db: Session = Depends(get_db)):
    return set_cart_variant(db, user, vid, body.quantity)


@router.get('/products/{pid}/recommendations')
def recommendations(pid: int, db: Session = Depends(get_db)):
    p = find_product(db, pid)
    tops = ['Shirts', 'T-Shirts', 'Polo Shirts', 'Tops', 'Sweaters', 'Hoodies']
    bottoms = ['Jeans', 'Trousers', 'Cargo Trousers', 'Skirts', 'Shorts', 'Joggers & Track Pants']
    target = bottoms if p.category in tops else tops if p.category in bottoms else ['Jackets', 'Sweaters', 'Coats & Blazers']
    query = select(Product).where(Product.active.is_(True), Product.stock > 0, Product.id != pid, Product.audience == p.audience, Product.brand != '', Product.category.in_(target))
    items = db.scalars(query.order_by((Product.brand == p.brand).desc(), Product.id).limit(4)).all()
    return {'reason': 'Complementary clothing from the same shopping section; no accessories or footwear.', 'items': [product_data(i) for i in items]}


@router.post('/orders/{oid}/requests', status_code=201)
def submit_request(oid: str, body: OrderRequestInput, user=Depends(current_user), db: Session = Depends(get_db)):
    lock_user(db, user)
    order = owned_order(db, oid, user, lock=True)
    existing = db.scalar(select(OrderRequest).where(OrderRequest.order_id == oid, OrderRequest.kind == body.kind))
    if existing: raise HTTPException(409, 'A request of this type already exists for this order.')
    if body.kind == 'cancellation' and order.status not in {'pending_payment', 'confirmed'}:
        raise HTTPException(409, 'Cancellation is available only before shipment.')
    if body.kind == 'return':
        if order.status != 'delivered' or not order.delivered_at:
            raise HTTPException(409, 'Returns are available after delivery.')
        delivered = order.delivered_at.replace(tzinfo=timezone.utc) if order.delivered_at.tzinfo is None else order.delivered_at
        if datetime.now(timezone.utc) > delivered + timedelta(days=settings().return_window_days):
            raise HTTPException(409, 'The return window has ended.')
    request = OrderRequest(id=str(uuid4()), order_id=oid, kind=body.kind, reason=body.reason.strip(), amount_paise=order.amount_paise, refund_status='not_started' if order.payment_id else 'not_required')
    db.add(request); db.commit()
    return request_data(request)


@router.get('/admin/requests')
def admin_requests(user=Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.execute(select(OrderRequest, Order).join(Order, Order.id == OrderRequest.order_id).order_by(OrderRequest.created_at.desc())).all()
    return [{**request_data(r), 'order_status': o.status, 'customer_id': o.user_id, 'is_demo': o.is_demo} for r, o in rows]


@router.patch('/admin/requests/{rid}')
def decide_request(rid: str, body: RequestDecisionInput, user=Depends(admin_user), db: Session = Depends(get_db)):
    initial = db.get(OrderRequest, rid)
    if not initial: raise HTTPException(404, 'Request not found.')
    initial_order = db.get(Order, initial.order_id)
    lock_user(db, initial_order.user_id)
    order = db.scalar(select(Order).where(Order.id == initial.order_id).with_for_update().execution_options(populate_existing=True))
    request = db.scalar(select(OrderRequest).where(OrderRequest.id == rid).with_for_update().execution_options(populate_existing=True))
    if body.action == 'retry_refund':
        if request.status not in {'approved', 'received'} or not order.payment_id:
            raise HTTPException(409, 'No approved refund is available to reconcile.')
        process_refund(db, request, order)
        return request_data(request)
    if body.action == 'reject':
        if request.status != 'requested': raise HTTPException(409, 'This request has already been decided.')
        request.status = 'rejected'
        request.refund_status = 'not_required'
    elif body.action == 'approve':
        if request.status == 'approved':
            if request.kind == 'cancellation': process_refund(db, request, order)
            return request_data(request)
        if request.status != 'requested': raise HTTPException(409, 'This request has already been decided.')
        if request.kind == 'cancellation':
            if order.status not in {'pending_payment', 'confirmed'}:
                raise HTTPException(409, 'The order can no longer be cancelled.')
            if order.status == 'pending_payment':
                if order.is_demo and not settings().razorpay_key_id.startswith('rzp_test_'):
                    raise HTTPException(503, 'Reconcile demo order payments using test-mode keys.')
                response = payments.provider('GET', f'orders/{order.razorpay_order_id}/payments')
                if not isinstance(response.get('items'), list): raise HTTPException(502, 'Could not reconcile order payments.')
                captured = next((p for p in response['items'] if p.get('status') == 'captured'), None)
                if captured:
                    payments.captured_payment(order, captured['id'])
                    mark_paid(db, order, captured['id'])
                    # mark_paid commits; reacquire the locks before changing cancellation state.
                    lock_user(db, order.user_id)
                    order = db.scalar(select(Order).where(Order.id == order.id).with_for_update().execution_options(populate_existing=True))
                    request = db.scalar(select(OrderRequest).where(OrderRequest.id == rid).with_for_update().execution_options(populate_existing=True))
                    if request.status != 'requested': raise HTTPException(409, 'Request changed; refresh its status.')
                    if order.status != 'confirmed': raise HTTPException(409, 'Order changed; refresh before approving cancellation.')
                elif any(p.get('status') == 'authorized' for p in response['items']):
                    raise HTTPException(409, 'A payment authorization is pending. Reconcile it before cancellation.')
            order.status = 'cancelled'
            release_stock(db, order)
        elif order.status != 'delivered':
            raise HTTPException(409, 'Only delivered orders can be returned.')
        request.status = 'approved'
    else:
        if request.kind != 'return' or request.status != 'approved' or order.status != 'delivered':
            raise HTTPException(409, 'Approve the return and receive the items before refunding.')
        request.status = 'received'
        order.status = 'returned'
        release_stock(db, order)
    request.admin_note = body.note.strip()
    request.updated_at = datetime.now(timezone.utc)
    db.commit()
    if (request.kind == 'cancellation' and request.status == 'approved') or request.status == 'received':
        process_refund(db, request, order)
    return request_data(request)


@router.post('/admin/products/{pid}/variants', status_code=201)
def add_variant(pid: int, body: VariantInput, user=Depends(admin_user), db: Session = Depends(get_db)):
    p = db.scalar(select(Product).where(Product.id == pid).with_for_update())
    if not p: raise HTTPException(404, 'Product not found.')
    variant = ProductVariant(product_id=pid, **body.model_dump())
    db.add(variant)
    try: sync_product(db, p); db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409, 'This size and colour combination already exists.')
    p.price_checked_at = None; db.commit()
    return variant_data(variant)


@router.put('/admin/variants/{vid}')
def edit_variant(vid: int, body: VariantInput, user=Depends(admin_user), db: Session = Depends(get_db)):
    initial = db.get(ProductVariant, vid)
    if not initial: raise HTTPException(404, 'Variant not found.')
    p = db.scalar(select(Product).where(Product.id == initial.product_id).with_for_update())
    v = db.scalar(select(ProductVariant).where(ProductVariant.id == vid).with_for_update().execution_options(populate_existing=True))
    if body.size != v.size or body.color != v.color:
        if db.scalar(select(OrderItem.id).where(OrderItem.variant_id == vid).limit(1)) or db.scalar(select(CartItem.id).where(CartItem.variant_id == vid).limit(1)):
            raise HTTPException(409, 'This variant is already referenced by a cart or order. Add a new variant and deactivate the old one instead of renaming it.')
    for key, value in body.model_dump().items(): setattr(v, key, value)
    p.price_checked_at = None
    try: sync_product(db, p); db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409, 'This size and colour combination already exists.')
    return variant_data(v)


@router.put('/admin/products/{pid}/gallery')
def gallery(pid: int, body: GalleryInput, user=Depends(admin_user), db: Session = Depends(get_db)):
    p = db.scalar(select(Product).where(Product.id == pid).with_for_update())
    if not p: raise HTTPException(404, 'Product not found.')
    p.gallery = body.images; p.image = body.images[0]; p.custom_gallery = True; db.commit()
    return product_data(p, detail=True)


@router.put('/admin/products/{pid}/size-guide')
def size_guide(pid: int, body: SizeGuideInput, user=Depends(admin_user), db: Session = Depends(get_db)):
    p = db.scalar(select(Product).where(Product.id == pid).with_for_update())
    if not p: raise HTTPException(404, 'Product not found.')
    p.size_guide = {**body.model_dump(), 'managed_by': 'admin'}; db.commit()
    return p.size_guide


def review_data(review):
    return dict(id=review.id, product_id=review.product_id, rating=review.rating, title=review.title,
        body=review.body, photos=review.photos, is_demo=review.is_demo, visible=review.visible,
        author=(review.author.name.split(' ')[0] or 'Customer'), verified_purchase=True, created_at=review.created_at)


@router.get('/products/{pid}/reviews')
def reviews(pid: int, page: int = Query(1, ge=1), db: Session = Depends(get_db)):
    find_product(db, pid)
    base = select(Review).where(Review.product_id == pid, Review.visible.is_(True))
    count = db.scalar(select(func.count()).select_from(base.subquery()))
    live_average = db.scalar(select(func.avg(Review.rating)).where(Review.product_id == pid, Review.visible.is_(True), Review.is_demo.is_(False)))
    demo_average = db.scalar(select(func.avg(Review.rating)).where(Review.product_id == pid, Review.visible.is_(True), Review.is_demo.is_(True)))
    rows = db.scalars(base.options(joinedload(Review.author)).order_by(Review.created_at.desc()).offset((page-1)*10).limit(10)).all()
    return {'items': [review_data(r) for r in rows], 'total': count, 'page': page,
        'average_rating': round(float(live_average), 1) if live_average else None,
        'demo_average_rating': round(float(demo_average), 1) if demo_average else None}


@router.get('/products/{pid}/review-eligibility')
def review_eligibility(pid: int, user=Depends(current_user), db: Session = Depends(get_db)):
    existing = db.scalar(select(Review).where(Review.user_id == user.id, Review.product_id == pid))
    item = db.scalar(select(OrderItem).join(Order, Order.id == OrderItem.order_id).where(
        Order.user_id == user.id, Order.status == 'delivered', Order.payment_id.is_not(None), OrderItem.product_id == pid))
    return {'eligible': bool(item) and not existing, 'already_reviewed': bool(existing), 'review_id': existing.id if existing else None}


@router.post('/products/{pid}/reviews', status_code=201)
def add_review(pid: int, body: ReviewInput, user=Depends(current_user), db: Session = Depends(get_db)):
    lock_user(db, user)
    find_product(db, pid)
    item = db.scalar(select(OrderItem).join(Order, Order.id == OrderItem.order_id).where(
        Order.user_id == user.id, Order.status == 'delivered', Order.payment_id.is_not(None), OrderItem.product_id == pid))
    if not item: raise HTTPException(403, 'Only customers with a paid, delivered order can review this product.')
    if db.scalar(select(Review).where(Review.user_id == user.id, Review.product_id == pid)):
        raise HTTPException(409, 'You have already reviewed this product.')
    order = db.get(Order, item.order_id)
    r = Review(user_id=user.id, product_id=pid, order_item_id=item.id, rating=body.rating,
        title=body.title.strip(), body=body.body.strip(), is_demo=order.is_demo)
    db.add(r); db.commit()
    return review_data(r)


@router.post('/reviews/{rid}/photos', status_code=201)
def upload_review_photo(rid: int, file: UploadFile = File(...), user=Depends(current_user), db: Session = Depends(get_db)):
    lock_user(db, user)
    review = db.scalar(select(Review).where(Review.id == rid, Review.user_id == user.id).with_for_update())
    if not review: raise HTTPException(404, 'Review not found.')
    if len(review.photos) >= 3: raise HTTPException(409, 'You can upload up to three photos per review.')
    raw = file.file.read(5_000_001)
    if len(raw) > 5_000_000: raise HTTPException(413, 'Each photo must be no larger than 5 MB.')
    if file.content_type not in {'image/jpeg', 'image/png', 'image/webp'}:
        raise HTTPException(422, 'Upload a JPEG, PNG or WebP photo.')
    try:
        image = Image.open(BytesIO(raw))
        if image.format not in {'JPEG', 'PNG', 'WEBP'}: raise ValueError('Unsupported image')
        if image.width * image.height > 20_000_000: raise HTTPException(413, 'Photo dimensions are too large.')
        image.load()
        image = ImageOps.exif_transpose(image).convert('RGB')
        image.thumbnail((1600, 1600))
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, 'The uploaded file is not a valid supported image.') from exc
    name = uuid4().hex + '.jpg'
    encoded = BytesIO()
    image.save(encoded, 'JPEG', quality=85, optimize=True)
    photo_url = save_photo(name, encoded.getvalue())
    review.photos = [*review.photos, photo_url]
    try: db.commit()
    except Exception:
        delete_photo(photo_url)
        raise
    return review_data(review)


@router.delete('/reviews/{rid}')
def delete_review(rid: int, user=Depends(current_user), db: Session = Depends(get_db)):
    lock_user(db, user)
    r = db.scalar(select(Review).where(Review.id == rid, Review.user_id == user.id))
    if not r: raise HTTPException(404, 'Review not found.')
    photos = list(r.photos)
    db.delete(r); db.commit()
    for url in photos:
        delete_photo(url)
    return {'message': 'Review removed.'}


@router.get('/admin/reviews')
def admin_reviews(user=Depends(admin_user), db: Session = Depends(get_db)):
    return [review_data(r) for r in db.scalars(select(Review).options(joinedload(Review.author)).order_by(Review.created_at.desc()).limit(100))]


@router.patch('/admin/reviews/{rid}')
def moderate_review(rid: int, body: ReviewVisibilityInput, user=Depends(admin_user), db: Session = Depends(get_db)):
    r = db.get(Review, rid)
    if not r: raise HTTPException(404, 'Review not found.')
    r.visible = body.visible; db.commit()
    return review_data(r)


@router.get('/admin/dashboard')
def dashboard(demo: bool = False, user=Depends(admin_user), db: Session = Depends(get_db)):
    paid = [Order.is_demo.is_(demo), Order.payment_id.is_not(None)]
    gross = db.scalar(select(func.coalesce(func.sum(Order.amount_paise), 0)).where(*paid))
    refunded = db.scalar(select(func.coalesce(func.sum(OrderRequest.amount_paise), 0)).join(Order, Order.id == OrderRequest.order_id).where(Order.is_demo.is_(demo), OrderRequest.refund_status == 'processed'))
    counts = dict(db.execute(select(Order.status, func.count()).where(Order.is_demo.is_(demo)).group_by(Order.status)).all())
    popular = db.execute(select(Product.id, Product.name, Product.image, func.sum(OrderItem.quantity).label('units'),
        func.sum(OrderItem.price_paise * OrderItem.quantity).label('revenue')).join(OrderItem, OrderItem.product_id == Product.id).join(Order, Order.id == OrderItem.order_id).where(
        *paid, Order.status.in_(['confirmed', 'shipped', 'delivered'])).group_by(Product.id, Product.name, Product.image).order_by(func.sum(OrderItem.quantity).desc()).limit(8)).all()
    low = db.execute(select(ProductVariant, Product).join(Product, Product.id == ProductVariant.product_id).where(
        Product.is_demo.is_(demo), Product.active.is_(True), ProductVariant.active.is_(True), ProductVariant.stock <= 5).order_by(ProductVariant.stock, Product.id).limit(30)).all()
    low_count = db.scalar(select(func.count()).select_from(ProductVariant).join(Product, Product.id == ProductVariant.product_id).where(Product.is_demo.is_(demo), Product.active.is_(True), ProductVariant.active.is_(True), ProductVariant.stock <= 5))
    since = datetime.now(timezone.utc) - timedelta(days=30)
    day = func.date(func.timezone('Asia/Kolkata', Order.created_at)) if db.bind.dialect.name == 'postgresql' else func.date(Order.created_at, '+5 hours', '+30 minutes')
    daily = db.execute(select(day, func.count(), func.sum(Order.amount_paise)).where(*paid, Order.created_at >= since).group_by(day).order_by(day)).all()
    recent = db.scalars(select(Order).where(Order.is_demo.is_(demo)).order_by(Order.created_at.desc()).limit(5)).all()
    pending_requests = db.scalar(select(func.count()).select_from(OrderRequest).join(Order, Order.id == OrderRequest.order_id).where(Order.is_demo.is_(demo), OrderRequest.status == 'requested'))
    return {'mode': 'demo' if demo else 'live', 'gross_paid_paise': gross, 'refunded_paise': refunded,
        'net_paid_paise': gross-refunded, 'order_counts': counts, 'pending_fulfillment': counts.get('confirmed', 0),
        'pending_requests': pending_requests,
        'popular_products': [dict(id=r.id, name=r.name, image=r.image, units=r.units, revenue_paise=r.revenue) for r in popular],
        'low_stock_count': low_count, 'low_stock': [{**variant_data(v), 'name': p.name, 'is_demo': p.is_demo} for v, p in low],
        'daily_sales': [dict(date=str(d), orders=n, amount_paise=amount) for d,n,amount in daily],
        'recent_orders': [order_data(o) for o in recent]}
