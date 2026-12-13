from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .config import database_url


def make_engine(owner=False):
    return create_engine(
        database_url(owner),
        pool_pre_ping=True,
        pool_size=4,
        max_overflow=1,
        connect_args={"connect_timeout": 4},
    )


def make_sessions(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)
