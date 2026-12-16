# scripts/reset_db.py
from app.core.database import Base, engine
from app import models, models_v2  # ensure all tables registered
Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)
from app.core.database import _ensure_unique_active_session_index
_ensure_unique_active_session_index()
print("DB reset complete")