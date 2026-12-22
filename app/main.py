from __future__ import annotations

import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.database import (
    delete_mention,
    get_dedup_index,
    get_stats,
    ingest_batch,
    init_db,
    list_mentions,
    list_runs,
    set_mention_favourite,
)
from app.models import FavouriteToggleRequest, IngestBatchRequest, IngestBatchResponse


STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Daily Updates",
    description="Third-party mention monitoring portal and deduplicating ingestion API.",
    version="1.0.0",
    lifespan=lifespan,
)


def require_ingest_key(authorization: Optional[str] = Header(default=None)) -> None:
    expected = os.environ.get("INGEST_API_KEY", "").strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Ingestion API key is not configured on the server.",
        )
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer token.",
        )
    provided = authorization[len("Bearer ") :].strip()
    if not secrets.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid ingestion API key.",
        )


@app.get("/api/health")
def api_health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/stats")
def api_stats() -> dict[str, object]:
    return get_stats()


@app.get("/api/mentions")
def api_mentions(
    source: Optional[str] = Query(default="all"),
    category: Optional[str] = Query(default=None),
    favourites_only: bool = Query(default=False),
    q: Optional[str] = Query(default=None),
    days: Optional[int] = Query(default=None, ge=1, le=365),
    sort: str = Query(default="published", pattern="^(published|discovered)$"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, object]:
    items, total = list_mentions(
        source=source,
        category=category,
        favourites_only=favourites_only,
        query=q,
        days=days,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    return {
        "items": [item.model_dump() for item in items],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@app.post("/api/mentions/{mention_id}/favourite")
def api_toggle_favourite(
    mention_id: int,
    payload: Optional[FavouriteToggleRequest] = None,
) -> dict[str, object]:
    desired = payload.is_favourite if payload is not None else None
    result = set_mention_favourite(mention_id, desired)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mention not found.")
    is_fav, fav_total = result
    return {"id": mention_id, "is_favourite": is_fav, "favourites_total": fav_total}


@app.get("/api/mentions/index")
def api_mentions_index(days: int = Query(default=60, ge=1, le=365)) -> dict[str, object]:
    """Compact index used by the daily automation to check already-captured URLs and stories."""
    entries = get_dedup_index(days=days)
    return {"count": len(entries), "items": entries}


@app.get("/api/runs")
def api_runs(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, object]:
    runs = list_runs(limit=limit)
    return {"runs": [r.model_dump() for r in runs]}


@app.post("/api/ingest", response_model=IngestBatchResponse, dependencies=[Depends(require_ingest_key)])
def api_ingest(payload: IngestBatchRequest) -> IngestBatchResponse:
    return ingest_batch(payload)


@app.delete("/api/mentions/{mention_id}", dependencies=[Depends(require_ingest_key)])
def api_delete_mention(mention_id: int) -> dict[str, object]:
    deleted = delete_mention(mention_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mention not found.")
    return {"deleted": True, "id": mention_id}


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API endpoint not found.")
    index_path = STATIC_DIR / "index.html"
    return FileResponse(index_path)
