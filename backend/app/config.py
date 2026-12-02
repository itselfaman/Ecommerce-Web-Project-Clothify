from functools import lru_cache
from typing import Literal
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    database_url: str = 'postgresql+psycopg://clothify:clothify@localhost:15432/clothify'
    redis_url: str = 'redis://localhost:16379/0'
    secret_key: str = Field(min_length=32)
    frontend_origins: str = 'http://localhost:5173'
    cookie_secure: bool = False
    admin_emails: str = ''
    smtp_host: str = 'localhost'
    smtp_port: int = 1025
    smtp_username: str = ''
    smtp_password: str = ''
    smtp_starttls: bool = False
    smtp_from: str = 'Clothify <hello@clothify.local>'
    email_provider: Literal['smtp', 'brevo'] = 'smtp'
    brevo_api_key: str = ''
    email_from: str = ''
    razorpay_key_id: str = ''
    razorpay_key_secret: str = ''
    razorpay_webhook_secret: str = ''
    upload_dir: str = 'uploads'
    media_backend: Literal['local', 'supabase'] = 'local'
    supabase_url: str = ''
    supabase_service_role_key: str = ''
    supabase_storage_bucket: str = 'review-photos'
    return_window_days: int = Field(default=7, ge=1, le=90)
    shipping_fee_paise: int = Field(default=4900, ge=0)
    free_shipping_threshold_paise: int = Field(default=99900, ge=0)
    delivery_min_business_days: int = Field(default=3, ge=1, le=30)
    delivery_max_business_days: int = Field(default=7, ge=1, le=60)
    serviceable_pincode_prefixes: str = ''

    @field_validator('database_url', mode='before')
    @classmethod
    def postgres_driver(cls, value):
        for prefix in ('postgres://', 'postgresql://'):
            if isinstance(value, str) and value.startswith(prefix):
                return 'postgresql+psycopg://' + value[len(prefix):]
        return value

    @property
    def origins(self):
        return [s.strip() for s in self.frontend_origins.split(',') if s.strip()]


@lru_cache
def settings():
    return Settings()
