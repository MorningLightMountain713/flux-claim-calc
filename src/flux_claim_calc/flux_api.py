import asyncio
import ssl
from datetime import UTC, datetime

import aiohttp
import certifi
from cachetools import TTLCache
from pydantic import ValidationError

from flux_claim_calc.models import ChainFees, NetworkStats, NodeCounts

FLUX_API = "https://api.runonflux.io"
FUSION_API = "https://fusion.runonflux.io"
_FLUX_SERVICE = "Flux API (api.runonflux.io)"
_FUSION_SERVICE = "Fusion (fusion.runonflux.io)"

_ssl_ctx = ssl.create_default_context(cafile=certifi.where())
_cache: TTLCache = TTLCache(maxsize=64, ttl=300)  # 5 min
_fee_cache: TTLCache = TTLCache(maxsize=4, ttl=3600)  # 1 hour
# While Fusion is failing, the last good fees are served from here so each request does not wait on it again.
_stale_fee_cache: TTLCache = TTLCache(maxsize=1, ttl=60)
_last_good_fees: ChainFees | None = None

_TIMEOUT_SECONDS = 15


class UpstreamError(Exception):
    """An upstream API could not supply usable data.

    `service` names the upstream as a user would recognise it; `reason` says what went wrong.
    """

    def __init__(self, service: str, reason: str):
        super().__init__(f"{service}: {reason}")
        self.service = service
        self.reason = reason

    @property
    def user_message(self) -> str:
        return f"{self.service} is unavailable: {self.reason}"


def _connector() -> aiohttp.TCPConnector:
    return aiohttp.TCPConnector(ssl=_ssl_ctx)


async def _fetch_json(session: aiohttp.ClientSession, service: str, url: str) -> dict:
    """GET a Flux-style `{status, data}` JSON envelope, raising UpstreamError on any failure."""
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=_TIMEOUT_SECONDS)) as resp:
            if resp.status >= 400:
                raise UpstreamError(service, f"HTTP {resp.status} {resp.reason or ''}".strip())
            body = await resp.json(content_type=None)
    except TimeoutError:
        raise UpstreamError(service, f"no response within {_TIMEOUT_SECONDS}s") from None
    except aiohttp.ClientError as e:
        raise UpstreamError(service, f"unreachable ({e})") from e
    except ValueError:
        raise UpstreamError(service, "returned a response that is not JSON") from None

    if not isinstance(body, dict):
        raise UpstreamError(service, "returned an unexpected response")
    if body.get("status") == "error":
        data = body.get("data")
        message = data.get("message") if isinstance(data, dict) else data
        raise UpstreamError(service, f"returned an error: {message or 'no message'}")
    return body


async def get_network_stats() -> NetworkStats:
    cached = _cache.get("network_stats")
    if cached is not None:
        return cached

    async with aiohttp.ClientSession(connector=_connector()) as session:
        node_data, subsidy_data = await asyncio.gather(
            _fetch_json(session, _FLUX_SERVICE, f"{FLUX_API}/daemon/getfluxnodecount"),
            _fetch_json(session, _FLUX_SERVICE, f"{FLUX_API}/daemon/getblocksubsidy"),
        )

    try:
        nodes = node_data["data"]
        stats = NetworkStats(
            block_reward=subsidy_data["data"]["miner"],
            cumulus_online=nodes["cumulus-enabled"],
            nimbus_online=nodes["nimbus-enabled"],
            stratus_online=nodes["stratus-enabled"],
        )
    except (KeyError, TypeError, ValidationError) as e:
        raise UpstreamError(_FLUX_SERVICE, f"returned network stats in an unexpected shape ({e!r})") from e
    _cache["network_stats"] = stats
    return stats


async def get_fees() -> ChainFees:
    """Current Fusion fees, or the last good fees marked stale while Fusion is failing.

    Raises UpstreamError only when Fusion fails and no fees have been fetched since startup.
    """
    global _last_good_fees
    cached = _fee_cache.get("fees") or _stale_fee_cache.get("fees")
    if cached is not None:
        return cached

    try:
        fees = await _fetch_fees()
    except UpstreamError as e:
        if _last_good_fees is None:
            raise
        stale = _last_good_fees.model_copy(update={"stale_reason": e.user_message})
        _stale_fee_cache["fees"] = stale
        return stale

    _stale_fee_cache.clear()
    _last_good_fees = fees
    _fee_cache["fees"] = fees
    return fees


async def _fetch_fees() -> ChainFees:
    async with aiohttp.ClientSession(connector=_connector()) as session:
        data = await _fetch_json(session, _FUSION_SERVICE, f"{FUSION_API}/fees")

    try:
        fee_data = data["data"]
        mining_fees = {k: v for k, v in fee_data["mining"].items() if k != "percentage"}
        swap_fees = {k: v for k, v in fee_data["swap"].items() if k not in ("percentage", "premiumPercentage", "main")}
        fees = ChainFees(
            mining=mining_fees,
            swap=swap_fees,
            swap_percentage=fee_data["swap"]["percentage"],
            swap_premium=fee_data["swap"]["premiumPercentage"],
            swap_main_fee=fee_data["swap"]["main"],
            fetched_at=datetime.now(UTC),
        )
    except (KeyError, TypeError, AttributeError, ValidationError) as e:
        raise UpstreamError(_FUSION_SERVICE, f"returned fees in an unexpected shape ({e!r})") from e
    return fees


async def get_nodes_for_address(address: str) -> NodeCounts:
    cache_key = f"nodes:{address}"
    cached = _cache.get(cache_key)
    if cached is not None:
        return cached

    async with aiohttp.ClientSession(connector=_connector()) as session:
        data = await _fetch_json(session, _FLUX_SERVICE, f"{FLUX_API}/daemon/viewdeterministicfluxnodelist/{address}")

    nodes = data.get("data") or []
    if not isinstance(nodes, list):
        raise UpstreamError(_FLUX_SERVICE, "returned the node list in an unexpected shape")
    counts = NodeCounts()
    for node in nodes:
        tier = node.get("tier", "").upper()
        if tier == "CUMULUS":
            counts.cumulus += 1
        elif tier == "NIMBUS":
            counts.nimbus += 1
        elif tier == "STRATUS":
            counts.stratus += 1

    _cache[cache_key] = counts
    return counts
