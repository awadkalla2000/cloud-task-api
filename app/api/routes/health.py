import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import __version__
from app.api.deps import DbSession
from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)


@router.get("/health", response_model=HealthResponse, responses={503: {"model": HealthResponse}})
def health(db: DbSession) -> HealthResponse | JSONResponse:
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("database_health_check_failed")
        body = HealthResponse(status="degraded", version=__version__, database="unavailable")
        return JSONResponse(body.model_dump(), status_code=503)
    return HealthResponse(status="ok", version=__version__, database="ok")
