import logging
import os
from importlib.metadata import version
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from flux_claim_calc.calculator import calculate_optimal_claim
from flux_claim_calc.flux_api import UpstreamError, get_fees, get_network_stats, get_nodes_for_address
from flux_claim_calc.models import ClaimResult, ManualCalcRequest, NetworkStats

app = FastAPI(title="Flux Claim Calculator", version=version("flux-claim-calc"))

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

log = logging.getLogger(__name__)


@app.exception_handler(UpstreamError)
async def upstream_error_handler(request: Request, exc: UpstreamError) -> JSONResponse:
    log.warning("upstream failure on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=502,
        content={"detail": exc.user_message, "service": exc.service},
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled error on %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": f"Internal error: {type(exc).__name__}: {exc}"},
    )


@app.get("/api/network", response_model=NetworkStats)
async def network_stats():
    """Get current network stats (cached)."""
    return await get_network_stats()


@app.post("/api/calculate", response_model=ClaimResult)
async def calculate_manual(req: ManualCalcRequest):
    """Calculate optimal claim from manual node counts."""
    from flux_claim_calc.models import NodeCounts

    user_nodes = NodeCounts(cumulus=req.cumulus, nimbus=req.nimbus, stratus=req.stratus)
    network = await get_network_stats()
    fees = await get_fees()
    return calculate_optimal_claim(user_nodes, network, fees)


@app.get("/api/calculate/{address}", response_model=ClaimResult)
async def calculate_by_address(address: str):
    """Calculate optimal claim by looking up nodes for a wallet address."""
    network, fees, user_nodes = await _fetch_all(address)

    if user_nodes.cumulus + user_nodes.nimbus + user_nodes.stratus == 0:
        raise HTTPException(status_code=404, detail=f"No nodes found for address {address}")

    return calculate_optimal_claim(user_nodes, network, fees)


async def _fetch_all(address: str):
    """Fetch network stats, fees, and user nodes concurrently."""
    import asyncio

    network, fees, user_nodes = await asyncio.gather(
        get_network_stats(),
        get_fees(),
        get_nodes_for_address(address),
    )
    return network, fees, user_nodes


# Serve Vue frontend — set STATIC_DIR env var, defaults to /app/static (Docker)
_static_dir = Path(os.getenv("STATIC_DIR", "/app/static"))
if _static_dir.exists():
    app.mount("/", StaticFiles(directory=_static_dir, html=True), name="frontend")
