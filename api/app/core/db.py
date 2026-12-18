"""数据库会话。

选型说明：M0 用同步 SQLAlchemy 2.0 + PyMySQL。
理由：积分账本依赖 SELECT ... FOR UPDATE 的显式事务，同步 Session 语义最直观；
FastAPI 的 def 端点会跑在线程池里，Worker（Celery）也是同步的，两边共用一套事务代码。
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    """ORM 基类。表结构以 db/schema.sql 为准，这里只做映射。"""


engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_recycle=1800,
    pool_size=10,
    max_overflow=20,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖：每请求一个 Session。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """脚本 / Worker 用：自动 commit / rollback。"""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
