from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database import get_db
from models import SystemLog
from schemas import SystemLogOut
from utils.auth import require_permission

router = APIRouter(
    prefix="/system-log", tags=["system-log"], dependencies=[Depends(require_permission("user_management"))]
)


@router.get("", response_model=list[SystemLogOut])
def get_system_log(
    level: Optional[Literal["INFO", "WARNING", "ERROR", "CRITICAL"]] = Query(None),
    limit: int = Query(200, ge=1, le=1000),
    before_id: Optional[int] = Query(None, description="Only entries older than this one"),
    db: Session = Depends(get_db),
):
    q = db.query(SystemLog)
    if level:
        q = q.filter(SystemLog.level == level)
    if before_id:
        q = q.filter(SystemLog.id < before_id)
    return q.order_by(SystemLog.id.desc()).limit(limit).all()
