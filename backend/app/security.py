import hashlib
import hmac
import secrets
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import parseaddr
import httpx
import jwt
from fastapi import Depends, HTTPException, Request
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy.orm import Session
from .config import settings
from .db import get_db
from .models import User


def get_redis():
    return Redis.from_url(settings().redis_url, decode_responses=True, socket_timeout=5)


def deliver_email(message):
    config = settings()
    if config.email_provider == 'brevo':
        sender_name, sender_email = parseaddr(config.email_from or config.smtp_from)
        if not config.brevo_api_key or not sender_email:
            raise HTTPException(503, 'Sign-in email service is not configured.')
        with httpx.Client(timeout=10) as client:
            result = client.post('https://api.brevo.com/v3/smtp/email',
                headers={'api-key': config.brevo_api_key, 'accept': 'application/json'},
                json={'sender': {'name': sender_name or 'Clothify', 'email': sender_email},
                      'to': [{'email': str(message['To'])}], 'subject': str(message['Subject']),
                      'textContent': message.get_content()})
            result.raise_for_status()
        return
    with smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=10) as smtp:
        if config.smtp_starttls:
            smtp.starttls(context=ssl.create_default_context())
        if config.smtp_username:
            smtp.login(config.smtp_username, config.smtp_password)
        smtp.send_message(message)


def digest(email, code):
    return hmac.new(settings().secret_key.encode(), f'{email}:{code}'.encode(), hashlib.sha256).hexdigest()


def hash_password(password):
    salt = secrets.token_hex(16)
    value = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600000).hex()
    return f'pbkdf2_sha256$600000${salt}${value}'


# Unknown accounts still perform the same password derivation work.
DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


def check_password(password, encoded):
    try:
        algorithm, rounds, salt, expected = (encoded or DUMMY_PASSWORD_HASH).split('$')
        if algorithm != 'pbkdf2_sha256' or int(rounds) != 600000:
            return False
        value = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(rounds)).hex()
        return hmac.compare_digest(value, expected) and bool(encoded)
    except (ValueError, TypeError):
        return False


def limit_password_login(email, ip, cache):
    key = hashlib.sha256(email.encode()).hexdigest()
    try:
        for scope, limit in [(f'password:email:{key}', 10), (f'password:ip:{ip}', 50)]:
            if cache.eval(LIMIT_SCRIPT, 1, scope, 900) > limit:
                raise HTTPException(429, 'Too many sign-in attempts. Try again in 15 minutes or use email OTP.')
    except RedisError as exc:
        raise HTTPException(503, 'Sign-in service unavailable.') from exc


# Atomic counters: every attempt gets the same TTL window, even across workers.
LIMIT_SCRIPT = '''
local n = redis.call('INCR', KEYS[1])
if n == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return n
'''
VERIFY_SCRIPT = '''
local value = redis.call('GET', KEYS[1])
if not value then return 0 end
local attempts = redis.call('INCR', KEYS[2])
if attempts == 1 then redis.call('EXPIRE', KEYS[2], 300) end
if attempts > 5 then redis.call('DEL', KEYS[1]); return 0 end
if value ~= ARGV[1] then return 0 end
redis.call('DEL', KEYS[1], KEYS[2])
return 1
'''


def send_otp(email, ip, cache):
    key = hashlib.sha256(email.encode()).hexdigest()
    try:
        for scope, limit in [(f'otp:email:{key}', 5), (f'otp:ip:{ip}', 20)]:
            if cache.eval(LIMIT_SCRIPT, 1, scope, 900) > limit:
                raise HTTPException(429, 'Too many requests. Please try again in 15 minutes.')
        if not cache.set(f'otp:cooldown:{key}', '1', ex=60, nx=True):
            raise HTTPException(429, 'Please wait 60 seconds before requesting another code.')
        code = f'{secrets.randbelow(1000000):06d}'
        cache.set(f'otp:code:{key}', digest(email, code), ex=300)
        # Attempts are not reset on resend, preventing brute-force limit bypass.
        message = EmailMessage()
        message['From'] = settings().smtp_from
        message['To'] = email
        message['Subject'] = 'Your Clothify sign-in code'
        message.set_content(f'Your Clothify code is {code}. It expires in 5 minutes. Do not share it.')
        deliver_email(message)
    except (RedisError, smtplib.SMTPException, OSError, httpx.HTTPError) as exc:
        raise HTTPException(503, 'Sign-in email service unavailable. Please retry later.') from exc


def verify_otp(email, code, cache):
    key = hashlib.sha256(email.encode()).hexdigest()
    try:
        result = cache.eval(VERIFY_SCRIPT, 2, f'otp:code:{key}', f'otp:attempts:{key}', digest(email, code))
    except RedisError as exc:
        raise HTTPException(503, 'Sign-in service unavailable.') from exc
    if result != 1:
        raise HTTPException(400, 'Invalid or expired code. Request a new code if needed.')


def current_user(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get('clothify_session')
    try:
        claims = jwt.decode(token or '', settings().secret_key, algorithms=['HS256'], options={'require': ['exp', 'sub']})
        user = db.get(User, int(claims['sub']))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(401, 'Please sign in to continue.')
    if not user or claims.get('ver', 0) != user.session_version:
        raise HTTPException(401, 'Please sign in to continue.')
    return user


def admin_user(user=Depends(current_user)):
    if user.role != 'admin':
        raise HTTPException(403, 'Admin access required.')
    return user


def session_token(user):
    return jwt.encode({'sub': str(user.id), 'ver': user.session_version or 0, 'exp': datetime.now(timezone.utc) + timedelta(days=7)}, settings().secret_key, algorithm='HS256')
