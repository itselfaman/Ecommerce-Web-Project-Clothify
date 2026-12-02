from datetime import datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base


def now():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100), default='')
    role: Mapped[str] = mapped_column(String(10), default='user')
    password_hash: Mapped[str | None] = mapped_column(String(255))
    session_version: Mapped[int] = mapped_column(Integer, default=0)


class CatalogImportState(Base):
    __tablename__ = 'catalog_import_state'
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))


class Product(Base):
    __tablename__ = 'products'
    __table_args__ = (CheckConstraint('price_paise > 0'), CheckConstraint('stock >= 0'))
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default='')
    category: Mapped[str] = mapped_column(String(60), index=True)
    brand: Mapped[str] = mapped_column(String(100), default='', index=True)
    audience: Mapped[str] = mapped_column(String(10), default='Men', index=True)
    mrp_paise: Mapped[int | None] = mapped_column(Integer)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    source_key: Mapped[str | None] = mapped_column(String(160), index=True, unique=True)
    source_url: Mapped[str] = mapped_column(String(700), default='')
    image_source_url: Mapped[str] = mapped_column(String(1000), default='')
    price_variant: Mapped[str] = mapped_column(String(180), default='')
    price_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    available_sizes: Mapped[list] = mapped_column(JSON, default=list)
    price_paise: Mapped[int] = mapped_column(Integer)
    image: Mapped[str] = mapped_column(String(500))
    stock: Mapped[int] = mapped_column(Integer, default=20)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    gallery: Mapped[list] = mapped_column(JSON, default=list)
    custom_gallery: Mapped[bool] = mapped_column(Boolean, default=False)
    size_guide: Mapped[dict] = mapped_column(JSON, default=dict)
    variants: Mapped[list['ProductVariant']] = relationship(lazy='selectin', cascade='all, delete-orphan')


class ProductVariant(Base):
    __tablename__ = 'product_variants'
    __table_args__ = (UniqueConstraint('product_id', 'size', 'color'), CheckConstraint('stock >= 0'), CheckConstraint('price_paise > 0'))
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey('products.id'), index=True)
    source_variant_key: Mapped[str | None] = mapped_column(String(100), unique=True)
    sku: Mapped[str] = mapped_column(String(120), default='')
    size: Mapped[str] = mapped_column(String(80), default='One Size')
    color: Mapped[str] = mapped_column(String(80), default='As pictured')
    stock: Mapped[int] = mapped_column(Integer, default=0)
    price_paise: Mapped[int] = mapped_column(Integer)
    mrp_paise: Mapped[int | None] = mapped_column(Integer)
    image: Mapped[str] = mapped_column(String(500), default='')
    source_url: Mapped[str] = mapped_column(String(700), default='')
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class CartItem(Base):
    __tablename__ = 'cart_items'
    __table_args__ = (UniqueConstraint('user_id', 'variant_id', name='uq_cart_user_variant'), CheckConstraint('quantity > 0'))
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey('products.id'))
    variant_id: Mapped[int] = mapped_column(ForeignKey('product_variants.id'), index=True)
    quantity: Mapped[int] = mapped_column(Integer)
    product: Mapped[Product] = relationship()
    variant: Mapped[ProductVariant] = relationship()


class WishlistItem(Base):
    __tablename__ = 'wishlist_items'
    __table_args__ = (UniqueConstraint('user_id', 'product_id'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey('products.id'))
    product: Mapped[Product] = relationship()


class Order(Base):
    __tablename__ = 'orders'
    __table_args__ = (UniqueConstraint('user_id', 'checkout_key'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    checkout_key: Mapped[str] = mapped_column(String(80))
    amount_paise: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default='pending_payment')
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    address: Mapped[str] = mapped_column(Text)
    razorpay_order_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    payment_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    tracking_number: Mapped[str] = mapped_column(String(120), default='')
    subtotal_paise: Mapped[int] = mapped_column(Integer, default=0)
    shipping_paise: Mapped[int] = mapped_column(Integer, default=0)
    shipping_address: Mapped[dict] = mapped_column(JSON, default=dict)
    delivery_window: Mapped[dict] = mapped_column(JSON, default=dict)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stock_released: Mapped[bool] = mapped_column(Boolean, default=False)
    requests: Mapped[list['OrderRequest']] = relationship(lazy='selectin')
    items: Mapped[list['OrderItem']] = relationship(cascade='all, delete-orphan', lazy='selectin')


class OrderItem(Base):
    __tablename__ = 'order_items'
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey('orders.id'), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey('products.id'))
    variant_id: Mapped[int | None] = mapped_column(ForeignKey('product_variants.id'))
    cart_item_id: Mapped[int | None] = mapped_column(Integer)
    size: Mapped[str] = mapped_column(String(80), default='')
    color: Mapped[str] = mapped_column(String(80), default='')
    name: Mapped[str] = mapped_column(String(180))
    image: Mapped[str] = mapped_column(String(500))
    price_paise: Mapped[int] = mapped_column(Integer)
    quantity: Mapped[int] = mapped_column(Integer)


class Address(Base):
    __tablename__ = 'addresses'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str] = mapped_column(String(10))
    line1: Mapped[str] = mapped_column(String(200))
    line2: Mapped[str] = mapped_column(String(200), default='')
    city: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(100))
    pincode: Mapped[str] = mapped_column(String(6))
    label: Mapped[str] = mapped_column(String(30), default='Home')
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)


class OrderRequest(Base):
    __tablename__ = 'order_requests'
    __table_args__ = (UniqueConstraint('order_id', 'kind'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey('orders.id'), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    reason: Mapped[str] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(20), default='requested')
    admin_note: Mapped[str] = mapped_column(String(1000), default='')
    amount_paise: Mapped[int] = mapped_column(Integer)
    refund_status: Mapped[str] = mapped_column(String(20), default='not_required')
    refund_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Review(Base):
    __tablename__ = 'reviews'
    __table_args__ = (UniqueConstraint('user_id', 'product_id'), CheckConstraint('rating >= 1 AND rating <= 5'))
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey('products.id'), index=True)
    order_item_id: Mapped[int] = mapped_column(ForeignKey('order_items.id'))
    rating: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(100), default='')
    body: Mapped[str] = mapped_column(String(2000))
    photos: Mapped[list] = mapped_column(JSON, default=list)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    visible: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    author: Mapped[User] = relationship()
