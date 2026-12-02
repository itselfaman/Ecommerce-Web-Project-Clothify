import json
import hashlib
import os
from datetime import datetime
from pathlib import Path
from sqlalchemy import and_, or_, select, text, update
from .db import SessionLocal
from .models import CatalogImportState, Product, ProductVariant, User
from .config import settings
from .commerce_services import sync_product


def seed_variants(db, product, source_variants):
    existing = db.scalars(select(ProductVariant).where(ProductVariant.product_id == product.id)).all()
    by_source = {v.source_variant_key: v for v in existing if v.source_variant_key}
    by_combo = {(v.size, v.color): v for v in existing}
    initial = not by_source
    available = product.stock
    if initial:
        # Retain migrated IDs for old carts/order references, but require a fresh size choice.
        for old in existing:
            old.stock = 0; old.active = False
    for index, item in enumerate(source_variants):
        v = by_source.get(item['source_variant_key'])
        if initial and not v:
            v = by_combo.get((item['size'], item['color']))
            if v:
                v.stock = available // len(source_variants) + (1 if index < available % len(source_variants) else 0)
                v.active = True
        if not v:
            units = available // len(source_variants) + (1 if index < available % len(source_variants) else 0) if initial else 0
            db.add(ProductVariant(product_id=product.id, stock=units, image=product.image, **item))
        else:
            for key, value in item.items():
                if key != 'active': setattr(v, key, value)
    current = {item['source_variant_key'] for item in source_variants}
    for old in existing:
        if old.source_variant_key and old.source_variant_key not in current: old.active = False
    sync_product(db, product)


def promote_admins(db):
    for email in settings().admin_emails.split(','):
        email = email.strip().lower()
        if not email: continue
        user = db.scalar(select(User).where(User.email == email))
        if user: user.role = 'admin'
        else: db.add(User(email=email, name='Store admin', role='admin'))


def main(snapshot=None):
    snapshot = snapshot or Path(__file__).resolve().parents[1] / 'brand-catalog.json'
    if not snapshot.exists(): raise RuntimeError('Run the branded catalog importer first.')
    content = snapshot.read_bytes()
    fingerprint = hashlib.sha256(content).hexdigest()
    with SessionLocal() as db:
        if db.bind.dialect.name == 'postgresql':
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext('clothify-catalog-seed'))"))
        state = db.get(CatalogImportState, 'brand-catalog')
        if os.environ.get('SEED_IF_CHANGED', '').lower() in {'true', '1', 'yes'} and state and state.fingerprint == fingerprint:
            promote_admins(db); db.commit()
            print('Catalog is unchanged; preserved existing inventory and accounts.')
            return
        data = json.loads(content)
        keys = {item['source_key'] for item in data}
        for item in data:
            values = dict(item)
            variants = values.pop('variant_data', [])
            values.pop('gallery_sources', None)
            values['price_checked_at'] = datetime.fromisoformat(values['price_checked_at']) if values.get('price_checked_at') else None
            product = db.scalar(select(Product).where(Product.source_key == values['source_key']))
            if not product:
                product = Product(**values); db.add(product); db.flush()
            elif product.is_demo:
                for key, value in values.items():
                    if key in {'stock', 'active', 'is_demo'}: continue
                    if key in {'gallery', 'image'} and product.custom_gallery: continue
                    if key == 'size_guide' and product.size_guide.get('managed_by') == 'admin': continue
                    setattr(product, key, value)
            else:
                continue
            if variants: seed_variants(db, product, variants)
            elif not product.variants:
                db.add(ProductVariant(product_id=product.id, size='One Size', color='As pictured', stock=product.stock,
                    price_paise=product.price_paise, mrp_paise=product.mrp_paise, image=product.image))
        db.execute(update(Product).where(or_(Product.brand == '', and_(Product.is_demo.is_(True), Product.source_key.is_not(None), Product.source_key.not_in(keys)))).values(active=False).execution_options(synchronize_session=False))
        promote_admins(db)
        if state: state.fingerprint = fingerprint
        else: db.add(CatalogImportState(key='brand-catalog', fingerprint=fingerprint))
        db.commit()
    print('Branded catalog, variant inventory and configured admin accounts are ready.')


if __name__ == '__main__': main()
