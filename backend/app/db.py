from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import settings


class Base(DeclarativeBase):
    pass


def engine_options(url):
    if str(url).startswith('postgresql+psycopg://'):
        # Transaction poolers such as Supavisor cannot use session prepared statements.
        return dict(pool_pre_ping=True, pool_size=3, max_overflow=2,
                    connect_args={'prepare_threshold': None})
    return dict(pool_pre_ping=True)


engine = create_engine(settings().database_url, **engine_options(settings().database_url))
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db():
    with SessionLocal() as session:
        yield session
