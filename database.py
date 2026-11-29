"""Compatibility exports for code not yet migrated to app.core.database."""

from app.core.database import Base, SessionLocal, engine, get_db

__all__ = ["Base", "SessionLocal", "engine", "get_db"]
