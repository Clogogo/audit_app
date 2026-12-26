"""Global application settings and feature controls."""
import json

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from models import AppSettings, AuditLog
from schemas import AppSettingsOut, AppSettingsUpdate
from utils.auth import get_current_user, require_permission

router = APIRouter(
    prefix="/settings",
    tags=["settings"],
    dependencies=[Depends(get_current_user)],
)


@router.get("", response_model=AppSettingsOut)
def get_settings(db: Session = Depends(get_db)):
    """Return global feature settings, with safe defaults before first save."""
    settings = db.query(AppSettings).first()
    if settings is None:
        return AppSettingsOut()
    return settings


@router.patch(
    "",
    response_model=AppSettingsOut,
    dependencies=[Depends(require_permission("user_management"))],
)
def update_settings(data: AppSettingsUpdate, db: Session = Depends(get_db)):
    """Update global feature settings. This endpoint can grow as settings are added."""
    settings = db.query(AppSettings).first()
    previous = settings.transaction_splits_enabled if settings else True
    if settings is None:
        settings = AppSettings(transaction_splits_enabled=data.transaction_splits_enabled)
        db.add(settings)
    else:
        settings.transaction_splits_enabled = data.transaction_splits_enabled

    db.flush()
    db.add(AuditLog(
        entity_type="app_settings",
        entity_id=settings.id or 0,
        action="update",
        old_values=json.dumps({"transaction_splits_enabled": previous}),
        new_values=json.dumps({"transaction_splits_enabled": data.transaction_splits_enabled}),
    ))
    db.commit()
    db.refresh(settings)
    return settings
