from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from datetime import datetime

DATABASE_URL = "postgresql+psycopg2://postgres:qqfaq@localhost:5432/terka"

from sqlalchemy.orm import declarative_base
from sqlalchemy import Column, BigInteger, DateTime, ForeignKey

Base = declarative_base()

class Queue(Base):
    __tablename__ = "queue"

    telegram_id = Column(
        BigInteger,
        ForeignKey("users.telegram_id"),
        primary_key=True,
    )
    joined_at = Column(DateTime, default=datetime.utcnow)


engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)

def main():
    db = SessionLocal()
    try:
        deleted = db.query(Queue).delete()
        db.commit()
        print(f"очередь очищена. удалено записей: {deleted}")
    except Exception as e:
        db.rollback()
        print(f"ошибка при очистке очереди: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
