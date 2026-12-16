# backend/app/models/base.py
"""
Shared base classes and mixins for all SQLAlchemy models.

Every model inherits from `Base`. Mixins provide reusable columns:
  - TimestampMixin: created_at, updated_at
  - SoftDeleteMixin: deleted_at (soft delete, never hard-delete)
"""
from sqlalchemy import Column, DateTime
from sqlalchemy.sql import func
from sqlalchemy.ext.declarative import declared_attr

from ..core.database import Base


class TimestampMixin:
    """Adds created_at and updated_at to a model."""
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        onupdate=func.now(),
        nullable=True,
    )


class SoftDeleteMixin:
    """
    Adds a `deleted_at` column for soft deletes.

    Rows are never hard-deleted; setting `deleted_at = now()` hides them.
    All queries MUST filter `deleted_at.is_(None)` unless explicitly
    querying deleted records (for audit/analytics).
    """
    deleted_at = Column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )