from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import json
import re
import httpx
from fastapi import HTTPException
from redis.exceptions import RedisError
from .config import settings


def lookup_pin(pin, cache):
    if not re.fullmatch(r'[1-9]\d{5}', pin):
        raise HTTPException(422, 'Enter a valid six-digit Indian PIN code.')
    key = 'postal:' + pin
    try:
        cached = cache.get(key)
        if cached: return json.loads(cached)
    except (RedisError, ValueError):
        pass
    try:
        response = httpx.get(f'https://api.postalpincode.in/pincode/{pin}', timeout=8)
        response.raise_for_status()
        data = response.json()[0]
        offices = data.get('PostOffice') or []
        if data.get('Status') != 'Success' or not offices:
            raise HTTPException(422, 'This PIN code was not found in the postal directory.')
        result = {'pincode': pin, 'district': offices[0]['District'], 'state': offices[0]['State'],
            'post_offices': list(dict.fromkeys(o['Name'] for o in offices)), 'postal_verified': True}
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        raise HTTPException(503, 'PIN lookup is temporarily unavailable. Please retry before checkout.') from exc
    try: cache.set(key, json.dumps(result), ex=86400)
    except RedisError: pass
    return result


def business_day(start, days):
    day = start
    while days:
        day += timedelta(days=1)
        if day.weekday() < 5: days -= 1
    return day


def quote_delivery(pin, subtotal, cache):
    info = lookup_pin(pin, cache)
    config = settings()
    prefixes = [p.strip() for p in config.serviceable_pincode_prefixes.split(',') if p.strip()]
    serviceable = not prefixes or any(pin.startswith(p) for p in prefixes)
    today = datetime.now(ZoneInfo('Asia/Kolkata')).date()
    latest = max(config.delivery_min_business_days, config.delivery_max_business_days)
    fee = 0 if subtotal >= config.free_shipping_threshold_paise else config.shipping_fee_paise
    return {**info, 'serviceable': serviceable, 'shipping_paise': fee,
        'free_shipping_threshold_paise': config.free_shipping_threshold_paise,
        'earliest_date': business_day(today, config.delivery_min_business_days).isoformat(),
        'latest_date': business_day(today, latest).isoformat(), 'carrier_verified': False,
        'note': 'Estimated delivery dates may change based on order confirmation and courier availability.'}
