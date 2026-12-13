"""HTTP layer. Thin: parses requests, calls OracleService, maps errors to status codes."""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import load_settings
from .fabric_client import FabricClient
from .index_store import IndexStore
from .service import OracleService, ServiceError


def create_app(settings=None) -> FastAPI:
    settings = settings or load_settings()
    store = IndexStore(settings.db_path)
    fabric = FabricClient(settings.cc_script, settings.fabric_timeout_s)
    svc = OracleService(
    store,
    fabric,
    allow_partial_writes=settings.allow_partial_writes,
    allow_partial_registrations=settings.allow_partial_registrations,
    seed_file=settings.recovery_seed_file,
)

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        svc.startup()
        yield

    app = FastAPI(title="Millet traceability backend", lifespan=lifespan)
    app.state.service = svc
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins),
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

    @app.exception_handler(ServiceError)
    async def _svc_err(_: Request, exc: ServiceError):
        return JSONResponse(status_code=exc.status,
                            content={"ok": False, "error": exc.code, "message": exc.message, **exc.extra})

    @app.get("/api/health")
    def health() -> Dict[str, Any]:
        return svc.health()

    @app.get("/api/batches")
    def batches(q: Optional[str] = None, crop: Optional[str] = None, status: Optional[str] = None):
        return {"source": "backend lookup index (confirmed commits and seeded recovery only)",
                "batches": store.list_index(q=q, crop=crop, status=status)}

    @app.get("/api/batches/{batch_id}")
    def batch(batch_id: str):
        return svc.batch_detail(batch_id)

    @app.post("/api/batches")
    def register(body: Dict[str, Any]):
        return svc.submit("register", body)

    @app.post("/api/transformations/preview")
    def preview(body: Dict[str, Any]):
        return svc.preview_transform(body)

    @app.post("/api/transformations")
    def transform(body: Dict[str, Any]):
        return svc.submit("transform", body)

    @app.post("/api/transfers")
    def transfer(body: Dict[str, Any]):
        return svc.submit("transfer", body)

    @app.post("/api/quality-events")
    def quality(body: Dict[str, Any]):
        return svc.submit("quality", body)

    @app.get("/api/overview")
    def overview():
        return svc.overview()

    @app.get("/api/batch-summaries")
    def batch_summaries():
        return svc.batch_summaries()

    @app.get("/api/transformations")
    def transformations():
        return svc.transformation_groups()

    @app.get("/api/batches/{batch_id}/lineage")
    def lineage(batch_id: str):
        return svc.lineage(batch_id)

    @app.get("/api/attempts")
    def attempts(status: Optional[str] = None, kind: Optional[str] = None):
        return {"source": "backend submission record; not a blockchain audit trail",
                "attempts": store.list_attempts(status=status, kind=kind), "counts": store.counts()}

    @app.post("/api/attempts/{attempt_id}/reconcile")
    def reconcile(attempt_id: str):
        return svc.reconcile(attempt_id)

    return app


def make_app() -> FastAPI:
    return create_app()
