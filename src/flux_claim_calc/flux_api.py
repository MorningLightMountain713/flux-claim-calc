import asyncio
import ssl

import aiohttp
import certifi
from cachetools import TTLCache

from flux_claim_calc.models import ChainFees, NetworkStats, NodeCounts

FLUX_API = "https://api.runonflux.io"
FUSION_API = "https://fusion.runonflux.io"

_ssl_ctx = ssl.create_default_context(cafile=certifi.where())
_cache: TTLCache = TTLCache(maxsize=64, ttl=300)  # 5 min
_fee_cache: TTLCache = TTLCache(maxsize=4, ttl=3600)  # 1 hour


def _connector() -> aiohttp.TCPConnector:
    return aiohttp.TCPConnector(ssl=_ssl_ctx)


async def _fetch_json(session: aiohttp.ClientSession, url: str) -> dict:
    async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
        resp.raise_for_status()
        return await resp.json()


async def get_network_stats() -> NetworkStats:
    cached = _cache.get("network_stats")
    if cached is not None:
        return cached

    async with aiohttp.ClientSession(connector=_connector()) as session:
        node_data, subsidy_data = await asyncio.gather(
            _fetch_json(session, f"{FLUX_API}/daemon/getfluxnodecount"),
            _fetch_json(session, f"{FLUX_API}/daemon/getblocksubsidy"),
        )

    nodes = node_data["data"]
    stats = NetworkStats(
        block_reward=subsidy_data["data"]["miner"],
        cumulus_online=nodes["cumulus-enabled"],
        nimbus_online=nodes["nimbus-enabled"],
        stratus_online=nodes["stratus-enabled"],
    )
    _cache["network_stats"] = stats
    return stats


async def get_fees() -> ChainFees:
    cached = _fee_cache.get("fees")
    if cached is not None:
        return cached

    async with aiohttp.ClientSession(connector=_connector()) as session:
        data = await _fetch_json(session, f"{FUSION_API}/fees")

    fee_data = data["data"]
    mining_fees = {k: v for k, v in fee_data["mining"].items() if k != "percentage"}
    swap_fees = {k: v for k, v in fee_data["swap"].items() if k not in ("percentage", "premiumPercentage", "main")}

    fees = ChainFees(
        mining=mining_fees,
        swap=swap_fees,
        swap_percentage=fee_data["swap"]["percentage"],
        swap_premium=fee_data["swap"]["premiumPercentage"],
        swap_main_fee=fee_data["swap"]["main"],
    )
    _fee_cache["fees"] = fees
    return fees


async def get_nodes_for_address(address: str) -> NodeCounts:
    cache_key = f"nodes:{address}"
    cached = _cache.get(cache_key)
    if cached is not None:
        return cached

    async with aiohttp.ClientSession(connector=_connector()) as session:
        data = await _fetch_json(session, f"{FLUX_API}/daemon/viewdeterministicfluxnodelist/{address}")

    nodes = data.get("data", [])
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
