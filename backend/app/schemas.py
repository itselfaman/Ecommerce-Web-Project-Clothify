from typing import Literal
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


class EmailInput(BaseModel):
    email: EmailStr


class OTPInput(EmailInput):
    otp: str = Field(pattern=r'^\d{6}$')
    name: str = Field(default='', max_length=100)
    password: str | None = Field(default=None, min_length=12, max_length=128)


class PasswordLoginInput(EmailInput):
    password: str = Field(min_length=1, max_length=128)


class QuantityInput(BaseModel):
    quantity: int = Field(ge=0, le=99)


class ProductInput(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default='', max_length=5000)
    category: str = Field(min_length=1, max_length=60)
    price_paise: int = Field(gt=0, le=100000000)
    mrp_paise: int | None = Field(default=None, gt=0, le=100000000)
    brand: str = Field(min_length=2, max_length=100)
    audience: Literal['Men', 'Women', 'Kids'] = 'Men'
    is_demo: bool = False
    image: str = Field(max_length=500)
    stock: int = Field(ge=0, le=1000000)
    active: bool = True

    @field_validator('category')
    @classmethod
    def clothing_only(cls, value):
        from .catalog import CATEGORIES
        if value not in CATEGORIES:
            raise ValueError('Choose a clothing category from the catalog taxonomy')
        return value

    @model_validator(mode='after')
    def valid_mrp(self):
        if self.mrp_paise is not None and self.mrp_paise < self.price_paise:
            raise ValueError('MRP cannot be below selling price')
        return self

    @field_validator('image')
    @classmethod
    def safe_image(cls, value):
        if not value.startswith(('https://', '/products/')):
            raise ValueError('Use an HTTPS image URL or /products/ asset path')
        return value


class AddressInput(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    phone: str = Field(pattern=r'^[6-9]\d{9}$')
    line1: str = Field(min_length=5, max_length=200)
    line2: str = Field(default='', max_length=200)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    pincode: str = Field(pattern=r'^[1-9]\d{5}$')
    label: str = Field(default='Home', min_length=1, max_length=30)
    is_default: bool = False

    @field_validator('name', 'line1', 'line2', 'city', 'state', 'label', mode='before')
    @classmethod
    def trim_text(cls, value):
        return value.strip()


class CheckoutInput(BaseModel):
    address_id: int | None = Field(default=None, gt=0)
    shipping_address: AddressInput | None = None
    checkout_key: str = Field(min_length=16, max_length=80)

    @model_validator(mode='after')
    def address_required(self):
        if (self.address_id is None) == (self.shipping_address is None):
            raise ValueError('Choose one saved address or provide one shipping address')
        return self


class PaymentInput(BaseModel):
    razorpay_payment_id: str = Field(max_length=100)
    razorpay_signature: str = Field(pattern=r'^[a-f0-9]{64}$')


class StatusInput(BaseModel):
    status: Literal['confirmed', 'shipped', 'delivered']
    tracking_number: str = Field(default='', max_length=120)


class VariantInput(BaseModel):
    size: str = Field(min_length=1, max_length=80)
    color: str = Field(min_length=1, max_length=80)
    sku: str = Field(default='', max_length=120)
    stock: int = Field(ge=0, le=1000000)
    price_paise: int = Field(gt=0, le=100000000)
    mrp_paise: int | None = Field(default=None, gt=0, le=100000000)
    image: str = Field(default='', max_length=500)
    active: bool = True

    @model_validator(mode='after')
    def validate_variant(self):
        if not self.size.strip() or not self.color.strip():
            raise ValueError('Size and colour cannot be blank')
        self.size = self.size.strip()
        self.color = self.color.strip()
        if self.mrp_paise is not None and self.mrp_paise < self.price_paise:
            raise ValueError('List price cannot be below selling price')
        if self.image and not self.image.startswith(('https://', '/products/')):
            raise ValueError('Use an HTTPS image or local product image')
        return self


class GuideRow(BaseModel):
    size: str = Field(min_length=1, max_length=40)
    chest: str = Field(default='', max_length=40)
    waist: str = Field(default='', max_length=40)
    hips: str = Field(default='', max_length=40)
    length: str = Field(default='', max_length=40)


class SizeGuideInput(BaseModel):
    unit: Literal['cm', 'in'] = 'cm'
    measurement_type: Literal['body', 'garment'] = 'body'
    rows: list[GuideRow] = Field(default_factory=list, max_length=30)
    image: str = Field(default='', max_length=500)
    source_url: str = Field(default='', max_length=700)
    note: str = Field(default='', max_length=1000)

    @field_validator('image')
    @classmethod
    def chart_image(cls, value):
        if value and not value.startswith(('https://', '/products/')):
            raise ValueError('Use an HTTPS or local product size-chart image')
        return value

    @field_validator('source_url')
    @classmethod
    def source_https(cls, value):
        if value and not value.startswith('https://'):
            raise ValueError('Size guide source must use HTTPS')
        return value


class GalleryInput(BaseModel):
    images: list[str] = Field(min_length=1, max_length=8)

    @field_validator('images')
    @classmethod
    def safe_images(cls, values):
        if any(len(v) > 500 or not v.startswith(('https://', '/products/')) for v in values):
            raise ValueError('Use HTTPS image URLs or /products/ assets')
        return list(dict.fromkeys(values))


class OrderRequestInput(BaseModel):
    @field_validator('reason', mode='before')
    @classmethod
    def trim_reason(cls, value):
        return value.strip() if isinstance(value, str) else value

    kind: Literal['cancellation', 'return']
    reason: str = Field(min_length=10, max_length=1000)


class RequestDecisionInput(BaseModel):
    action: Literal['approve', 'reject', 'receive_return', 'retry_refund']
    note: str = Field(default='', max_length=1000)


class ReviewInput(BaseModel):
    @field_validator('title', 'body', mode='before')
    @classmethod
    def trim_review(cls, value):
        return value.strip() if isinstance(value, str) else value

    rating: int = Field(ge=1, le=5)
    title: str = Field(default='', max_length=100)
    body: str = Field(min_length=10, max_length=2000)


class ReviewVisibilityInput(BaseModel):
    visible: bool
