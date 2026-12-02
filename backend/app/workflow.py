from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import select
from .config import settings
from .models import CartItem, Order, OrderRequest, Product, ProductVariant
from .commerce_services import sync_product
from . import payments


def release_stock(db, order):
    if order.stock_released: return
    for item in sorted(order.items, key=lambda i: (i.product_id, i.variant_id or 0)):
        p = db.scalar(select(Product).where(Product.id == item.product_id).with_for_update().execution_options(populate_existing=True))
        if item.variant_id:
            v = db.scalar(select(ProductVariant).where(ProductVariant.id == item.variant_id).with_for_update().execution_options(populate_existing=True))
            v.stock += item.quantity
            sync_product(db, p)
        else:
            p.stock += item.quantity
    order.stock_released = True


def process_refund(db, request, order):
    request = db.scalar(select(OrderRequest).where(OrderRequest.id == request.id).with_for_update().execution_options(populate_existing=True))
    if request.refund_status == 'processed': return
    if not order.payment_id:
        request.refund_status = 'not_required'
        db.commit(); return
    # Persist approval before contacting the provider; the stable request ID makes retries safe.
    request.refund_status = 'pending'
    request.updated_at = datetime.now(timezone.utc)
    db.commit()
    if order.is_demo and not settings().razorpay_key_id.startswith('rzp_test_'):
        raise HTTPException(503, 'Demo order refunds require Razorpay test-mode keys.')
    try:
        if request.refund_id:
            refund = payments.provider('GET', f'refunds/{request.refund_id}')
        else:
            refund = payments.provider('POST', f'payments/{order.payment_id}/refund',
                {'amount': request.amount_paise, 'speed': 'normal', 'receipt': request.id},
                headers={'X-Refund-Idempotency': request.id})
        if (refund.get('amount') != request.amount_paise or refund.get('payment_id') != order.payment_id
                or refund.get('currency') != 'INR' or not str(refund.get('id', '')).startswith('rfnd_')):
            raise HTTPException(502, 'Refund response did not match the approved request.')
        request = db.scalar(select(OrderRequest).where(OrderRequest.id == request.id).with_for_update().execution_options(populate_existing=True))
        if request.refund_status == 'processed': return
        request.refund_id = refund['id']
        request.refund_status = refund.get('status') if refund.get('status') in {'processed', 'failed'} else 'pending'
        db.commit()
    except HTTPException:
        # An unknown network outcome remains pending; retrying uses the identical idempotency key.
        db.rollback()
        raise


def mark_paid(db, order, payment_id):
    if order.status == 'pending_payment':
        order.status = 'confirmed'
        order.payment_id = payment_id
        for request in order.requests:
            if request.kind == 'cancellation' and request.status == 'requested': request.refund_status = 'not_started'
        for purchased in order.items:
            query = select(CartItem).where(CartItem.user_id == order.user_id)
            if purchased.cart_item_id:
                query = query.where(CartItem.id == purchased.cart_item_id)
            else:
                query = query.where(CartItem.variant_id == purchased.variant_id)
            item = db.scalar(query)
            if item and item.variant_id == purchased.variant_id:
                if item.quantity <= purchased.quantity: db.delete(item)
                else: item.quantity -= purchased.quantity
        db.commit()
    elif order.status == 'cancelled':
        # A provider checkout window can still capture after an unpaid cancellation.
        # Keep the cancellation, do not remove a new cart, and refund the late capture.
        order.payment_id = payment_id
        request = db.scalar(select(OrderRequest).where(OrderRequest.order_id == order.id,
            OrderRequest.kind == 'cancellation', OrderRequest.status == 'approved'))
        db.commit()
        if request: process_refund(db, request, order)


def reconcile_refund(db, entity):
    from sqlalchemy import or_
    from .commerce_services import lock_user
    request = db.scalar(select(OrderRequest).where(or_(OrderRequest.refund_id == entity.get('id', ''), OrderRequest.id == entity.get('receipt', ''))))
    if not request: return
    order = db.get(Order, request.order_id)
    lock_user(db, order.user_id)
    order = db.scalar(select(Order).where(Order.id == order.id).with_for_update().execution_options(populate_existing=True))
    request = db.scalar(select(OrderRequest).where(OrderRequest.id == request.id).with_for_update().execution_options(populate_existing=True))
    if request.status not in {'approved', 'received'} or request.refund_status == 'processed': return
    refund = payments.provider('GET', f"refunds/{entity['id']}")
    if refund.get('amount') != request.amount_paise or refund.get('payment_id') != order.payment_id or refund.get('currency') != 'INR':
        raise HTTPException(400, 'Refund does not match the approved order request.')
    request.refund_id = refund['id']
    request.refund_status = refund.get('status') if refund.get('status') in {'processed', 'failed'} else 'pending'
    request.updated_at = datetime.now(timezone.utc)
    db.commit()
