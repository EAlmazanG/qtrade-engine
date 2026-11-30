import io
import json
import os
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Annotated
from uuid import UUID, uuid4
from zipfile import ZipFile

import duckdb
import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi import Path as ApiPath
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from qtrade_adapters.equities import Feed, validate_symbols
from qtrade_research.alpaca import collect_history
from qtrade_research.alpaca_evidence import Provider, write_snapshot
from qtrade_research.market_credentials import (
    MAX_CREDENTIAL_BYTES,
    MarketCredentials,
    credential_token,
    read_credentials,
)
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.trustedhost import TrustedHostMiddleware

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["research-capture", "testserver"])
root = Path(os.environ.get("QTRADE_CAPTURE_DIR", "/data"))
alpaca_credentials: MarketCredentials | None = None
massive_key: str | None = None
download_slot = Lock()
ProviderPath = Annotated[Provider, ApiPath()]


class HistoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day: date
    symbols: Annotated[list[str], Field(min_length=1, max_length=5)]
    provider: Provider = "alpaca"
    feed: Feed = "iex"


@app.middleware("http")
async def prevent_caching(request: Request, call_next: RequestResponseEndpoint) -> Response:
    response: Response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_input(_request: Request, _error: RequestValidationError) -> JSONResponse:
    return JSONResponse({"error": "Invalid request"}, status_code=422)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/connections")
def connections() -> dict[Provider, bool]:
    return {"alpaca": alpaca_credentials is not None, "massive": massive_key is not None}


@app.put("/connections/{provider}", status_code=204)
async def store(provider: ProviderPath, request: Request) -> Response:
    global alpaca_credentials, massive_key
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise HTTPException(415, "Expected JSON")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_CREDENTIAL_BYTES:
            raise HTTPException(413, "Credential input exceeds the size limit")
        raw.extend(chunk)
    try:
        if provider == "massive":
            payload = json.loads(raw)
            if not isinstance(payload, dict) or set(payload) != {"massive_key"}:
                raise ValueError
            massive_key = credential_token(payload["massive_key"])
        else:
            alpaca_credentials = read_credentials(io.BytesIO(raw), massive=False)
    except (ValueError, RecursionError):
        raise HTTPException(422, "Invalid market-data credentials") from None
    return Response(status_code=204)


@app.delete("/connections/{provider}", status_code=204)
def remove(provider: ProviderPath) -> Response:
    global alpaca_credentials, massive_key
    if provider == "alpaca":
        alpaca_credentials = None
    else:
        massive_key = None
    return Response(status_code=204)


def download(payload: HistoryRequest, credentials: MarketCredentials) -> dict[str, object]:
    symbols = validate_symbols(payload.symbols)
    snapshot = collect_history(payload.day, symbols, payload.feed, payload.provider, credentials)
    bundle = uuid4().hex
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as temporary:
        stage = Path(temporary)
        snapshot_dir = stage / "snapshot"
        snapshot_id = write_snapshot(snapshot_dir, snapshot)
        output = stage / "bundle"
        output.mkdir()
        with ZipFile(output / "evidence.zip", "w") as archive:
            for name in ("manifest.json", "bars.parquet"):
                archive.write(snapshot_dir / name, name)
        output.rename(root / bundle)
    return {
        "bundle": bundle,
        "snapshot_id": snapshot_id,
        "observations": len(snapshot.observations),
    }


@app.post("/history", status_code=201)
async def history(payload: HistoryRequest) -> dict[str, object]:
    alpaca, massive = alpaca_credentials, massive_key
    if alpaca is None or (payload.provider == "massive" and massive is None):
        raise HTTPException(409, "Connect the required providers before downloading")
    if not download_slot.acquire(blocking=False):
        raise HTTPException(409, "A session download is already running")
    try:
        credentials = MarketCredentials(
            alpaca.alpaca_key,
            alpaca.alpaca_secret,
            massive if payload.provider == "massive" else None,
        )
        return await run_in_threadpool(download, payload, credentials)
    except httpx.RequestError:
        raise HTTPException(502, "The market data provider is currently unreachable") from None
    except (ValueError, ArithmeticError, OSError, duckdb.Error):
        raise HTTPException(
            422, "Download failed. Check the date, symbols and provider access."
        ) from None
    finally:
        download_slot.release()


@app.get("/history/{bundle}")
def evidence(bundle: UUID) -> FileResponse:
    path = root / bundle.hex / "evidence.zip"
    if not path.is_file():
        raise HTTPException(404, "Session evidence not found")
    return FileResponse(
        path, filename=f"market-session-{bundle.hex}.zip", media_type="application/zip"
    )
