from datetime import datetime
from sqlalchemy import (
    create_engine,
    Column,
    BigInteger,
    String,
    DateTime,
    ForeignKey,
    text,
)
from sqlalchemy.orm import declarative_base, sessionmaker

from config import DATABASE_URL

engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    telegram_id = Column(BigInteger, primary_key=True)
    stage_name = Column(String, nullable=False)
    last_terka_used_at = Column(DateTime, nullable=True)


class Queue(Base):
    __tablename__ = "queue"
    telegram_id = Column(BigInteger, ForeignKey("users.telegram_id"), primary_key=True)
    joined_at = Column(DateTime, default=datetime.utcnow, server_default=text("CURRENT_TIMESTAMP"))


class PendingAccept(Base):
    __tablename__ = "pending_accept"
    telegram_id = Column(BigInteger, primary_key=True)
    expires_at = Column(DateTime, nullable=False)


Base.metadata.create_all(engine)


def get_db():
    return SessionLocal()
