"""Independent, read-only dashboard entry point."""
import logging
from importlib.resources import files
import json
import sqlite3

from fastapi import FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from .history import History, public_json
from .runtime import RuntimeReader

LOGGER = logging.getLogger(__name__)
ASSETS = {"monitor.js": "text/javascript", "monitor.css": "text/css"}


class PrivateResponse(JSONResponse):
    def __init__(self, content, **options):
        super().__init__(public_json(content), headers={"Cache-Control": "no-store",
                                                       "X-Content-Type-Options": "nosniff"}, **options)


def create_monitor_app(settings):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, default_response_class=PrivateResponse)
    assets = files("naiyue_rag.monitor").joinpath("assets")
    history = History(settings.trace.path_at(settings.data_root))
    runtime = RuntimeReader(settings)

    @app.exception_handler(RequestValidationError)
    def invalid_request(_request, _error):
        return PrivateResponse({"code": "monitor_invalid_request"}, status_code=400)

    @app.exception_handler(ValueError)
    def value_error(_request, error):
        code = str(error)
        if code in {"trace_task_not_found", "trace_event_not_found", "trace_payload_not_found", "monitor_attempt_not_found"}:
            return PrivateResponse({"code": code}, status_code=404)
        if code.startswith("monitor_invalid") or code == "trace_invalid_cursor":
            return PrivateResponse({"code": code}, status_code=400)
        LOGGER.warning("monitor_archive_invalid error_type=%s", type(error).__name__)
        return PrivateResponse({"code": "monitor_archive_invalid"}, status_code=503)

    @app.exception_handler(sqlite3.Error)
    @app.exception_handler(OSError)
    def storage_error(_request, error):
        LOGGER.warning("monitor_storage_unavailable error_type=%s", type(error).__name__)
        return PrivateResponse({"code": "monitor_storage_unavailable"}, status_code=503)

    @app.get("/")
    @app.get("/requests")
    @app.get("/requests/{record_id}")
    @app.get("/traces/{record_id}")
    def shell(record_id=None):
        return Response(assets.joinpath("index.html").read_text(encoding="utf-8"), media_type="text/html", headers={
            "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
        })

    @app.get("/assets/{name}")
    def asset(name: str):
        if name not in ASSETS:
            raise HTTPException(404)
        return Response(assets.joinpath(name).read_bytes(), media_type=ASSETS[name],
                        headers={"X-Content-Type-Options": "nosniff"})

    @app.get("/api/overview")
    def overview(minutes: int = Query(60, ge=1, le=10080), from_us: int | None = None, to_us: int | None = None):
        return runtime.overview(minutes, from_us, to_us)

    @app.get("/api/requests")
    def requests(limit: int = Query(50, ge=1, le=1000), cursor: str | None = None,
                 request_id: str | None = None, task_id: str | None = None, status: str | None = None,
                 min_ms: int | None = Query(None, ge=0), sort: str = "recent",
                 from_us: int | None = None, to_us: int | None = None):
        return runtime.attempts(limit=limit, raw_cursor=cursor, request_id=request_id, task_id=task_id,
                                status=status, min_ms=min_ms, sort=sort, from_us=from_us, to_us=to_us)

    @app.get("/api/requests/{attempt_id}")
    def request_detail(attempt_id: str):
        item = runtime.detail(attempt_id)
        if item["task_id"]:
            try:
                with history.snapshot() as (db, now, owner):
                    item["archive_current"] = history._visible(db, item["task_id"], now, owner)["archive_status"]
            except (ValueError, sqlite3.Error, OSError) as error:
                LOGGER.info("monitor_archive_unavailable error_type=%s", type(error).__name__)
        return item

    @app.get("/api/traces")
    def traces(limit: int = Query(50, ge=1, le=1000), cursor: str | None = None,
               request_id: str | None = None, task_id: str | None = None, status: str | None = None,
               from_us: int | None = None, to_us: int | None = None):
        return history.tasks(limit, cursor, dict(task_id=task_id, request_id=request_id, status=status,
                                                  from_us=from_us, to_us=to_us))

    @app.get("/api/traces/{task_id}")
    def trace(task_id: str, cursor: int = Query(0, ge=0, le=2**63 - 1), limit: int = Query(50, ge=1, le=1000)):
        if not history.path.exists():
            raise ValueError("trace_task_not_found")
        return history.events(task_id, cursor, limit)

    @app.get("/api/traces/{task_id}/stages/{event_id}")
    def stage(task_id: str, event_id: str, cursor: int | None = Query(None, ge=0, le=2**63 - 1),
              limit: int = Query(100, ge=1, le=1000)):
        return history.read_stage(task_id, event_id, cursor, limit)

    @app.get("/api/traces/{task_id}/searches/{event_id}/ranks")
    def ranks(task_id: str, event_id: str, chunk_id: str | None = None, document_id: str | None = None,
              source_path: str | None = None):
        return history.ranks(task_id, event_id, chunk_id, document_id, source_path)

    @app.get("/api/traces/{task_id}/events/{event_id}/payloads/{role}/{ordinal}")
    def payload(task_id: str, event_id: str, role: str, ordinal: int,
                cursor: int = Query(0, ge=0), limit: int = Query(16000, ge=1, le=64000)):
        body = history.read_payload(task_id, dict(event_id=event_id, role=role, ordinal=ordinal)).decode("utf-8")
        if role not in {"question", "attachment", "answer", "chunk_body", "passage"}:
            body = json.dumps(public_json(json.loads(body)), ensure_ascii=False, indent=2)
        end = cursor + limit
        return {"text": body[cursor:end], "next_cursor": end if end < len(body) else None}

    return app


def run_monitor(settings, port=None):
    import uvicorn

    port = port if port is not None else settings.monitoring.port
    if port is None or not 1 <= port <= 65535:
        print("请通过 --port 或 monitoring.port 指定 1–65535 之间的端口。")
        return 2
    uvicorn.run(create_monitor_app(settings), host=settings.monitoring.host, port=port,
                proxy_headers=False, access_log=False)
    return 0
