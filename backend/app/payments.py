import hashlib
import hmac
import httpx
from fastapi import HTTPException
from .config import settings


def provider(method, path, payload=None, headers=None):
    config = settings()
    if not config.razorpay_key_id or not config.razorpay_key_secret:
        raise HTTPException(503, 'Payments are not configured yet. Please contact the store.')
    try:
        with httpx.Client(timeout=20) as client:
            result = client.request(method, f'https://api.razorpay.com/v1/{path}',
                auth=(config.razorpay_key_id, config.razorpay_key_secret), json=payload, headers=headers)
            result.raise_for_status()
            return result.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, 'Payment provider unavailable. Please retry this order.') from exc


def verify_signature(order_id, payment_id, signature):
    expected = hmac.new(settings().razorpay_key_secret.encode(),
        f'{order_id}|{payment_id}'.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(400, 'Invalid payment signature.')


def captured_payment(order, payment_id):
    payment = provider('GET', f'payments/{payment_id}')
    if (payment.get('order_id') != order.razorpay_order_id or
        payment.get('amount') != order.amount_paise or payment.get('currency') != 'INR'):
        raise HTTPException(400, 'Payment does not match this order.')
    if payment.get('status') != 'captured':
        raise HTTPException(409, 'Payment capture is pending. Your order will update after confirmation.')
