from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.settings import get_settings

settings = get_settings()
engine = create_engine(settings.database_url, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def lock_catalog(db: Session) -> None:
    # Reserve the SQLite writer before checking dependencies or publishing immutable files.
    db.connection().exec_driver_sql("UPDATE research_datasets SET id=id WHERE 0")
