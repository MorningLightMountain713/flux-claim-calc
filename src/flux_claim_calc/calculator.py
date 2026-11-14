import math

from flux_claim_calc.models import (
    ChainFees,
    ClaimResult,
    EarningsBreakdown,
    NetworkStats,
    NodeCounts,
    TierEarnings,
)

# Collateral per Cumulus node (used for r calculation)
CUMULUS_COLLATERAL = 1000

# Tier shares of a block, per side, at the base subsidy. Consensus pays each
# tier this fraction of the current subsidy, so the shares shrink with every
# annual 10% subsidy reduction.
BASE_BLOCK_SUBSIDY = 14.0
TIER_BASE_REWARD_PER_BLOCK = {
    "cumulus": 1.0,
    "nimbus": 3.5,
    "stratus": 9.0,
}


def tier_reward_per_block(tier: str, block_reward: float) -> float:
    """FLUX paid to one tier per block, per side, at the given block subsidy."""
    return TIER_BASE_REWARD_PER_BLOCK[tier] * block_reward / BASE_BLOCK_SUBSIDY


def compute_fixed_fee(fees: ChainFees) -> float:
    """Sum of all per-chain mining + swap fees."""
    total = 0.0
    chains = set(fees.mining.keys()) | set(fees.swap.keys())
    for chain in chains:
        total += fees.mining.get(chain, 0.0)
        total += fees.swap.get(chain, 0.0)
    return total


def compute_variable_rate(fees: ChainFees) -> float:
    """Total variable fee rate (swap percentage + premium)."""
    return fees.swap_percentage + fees.swap_premium


def compute_daily_earnings_per_node(
    tier: str, nodes_online: int, block_reward: float, blocks_per_day: int = 2880
) -> float:
    """Daily earnings per node for one side (main or parallel)."""
    reward_per_block = tier_reward_per_block(tier, block_reward)
    # Total reward pool for this tier per day = reward_per_block * blocks_per_day
    # Split among all online nodes of this tier
    return (reward_per_block * blocks_per_day) / nodes_online


def compute_r(network: NetworkStats) -> float:
    """Daily return per FLUX staked as Cumulus collateral (both sides)."""
    daily_per_side = compute_daily_earnings_per_node(
        "cumulus", network.cumulus_online, network.block_reward, network.blocks_per_day
    )
    return (daily_per_side * 2) / CUMULUS_COLLATERAL


def compute_earnings(user_nodes: NodeCounts, network: NetworkStats) -> EarningsBreakdown:
    """Compute per-tier earnings and total daily parallel rate R."""
    tiers = []
    total_parallel = 0.0

    for tier, count, online in [
        ("cumulus", user_nodes.cumulus, network.cumulus_online),
        ("nimbus", user_nodes.nimbus, network.nimbus_online),
        ("stratus", user_nodes.stratus, network.stratus_online),
    ]:
        if count == 0 or online == 0:
            continue

        daily_per_side = compute_daily_earnings_per_node(tier, online, network.block_reward, network.blocks_per_day)

        tier_earnings = TierEarnings(
            tier=tier,
            reward_per_block=tier_reward_per_block(tier, network.block_reward),
            nodes_online=online,
            daily_per_node_per_side=daily_per_side,
            daily_per_node_total=daily_per_side * 2,
        )
        tiers.append(tier_earnings)
        total_parallel += daily_per_side * count

    return EarningsBreakdown(tiers=tiers, total_daily_parallel=total_parallel)


def calculate_optimal_claim(  # noqa: N806
    user_nodes: NodeCounts, network: NetworkStats, fees: ChainFees
) -> ClaimResult:
    """Run the EOQ calculation. Uses K, R, T as standard EOQ notation."""
    K = compute_fixed_fee(fees)  # noqa: N806
    variable_rate = compute_variable_rate(fees)
    r = compute_r(network)
    earnings = compute_earnings(user_nodes, network)
    R = earnings.total_daily_parallel  # noqa: N806

    if R <= 0 or r <= 0:
        return ClaimResult(
            user_nodes=user_nodes,
            network=network,
            fixed_fee=K,
            variable_rate=variable_rate,
            fees_fetched_at=fees.fetched_at,
            fees_stale_reason=fees.stale_reason,
            earnings=earnings,
            r=r,
            R=R,
            optimal_amount=0,
            optimal_interval_days=0,
            fee_at_optimal=0,
            fee_percent_at_optimal=0,
            daily_cost_at_optimal=0,
            fixed_cost_per_day=0,
            opportunity_cost_per_day=0,
        )

    # EOQ formula
    T_star = math.sqrt((2 * K) / (r * R))  # noqa: N806
    x_star = R * T_star

    # The EOQ gives a gross claim amount. Check if the NET (after fees)
    # is enough to stake at least one Cumulus node. If not, the opportunity
    # cost model breaks — you can't invest the proceeds.
    # Minimum gross claim to net 1 Cumulus collateral:
    #   x - (K + variable_rate * x) >= COLLATERAL
    #   x * (1 - variable_rate) >= COLLATERAL + K
    min_claim = math.ceil((CUMULUS_COLLATERAL + K) / (1 - variable_rate))
    net_at_eoq = x_star - K - variable_rate * x_star

    below_collateral = net_at_eoq < CUMULUS_COLLATERAL
    warning = None
    if below_collateral:
        x_star = min_claim
        T_star = x_star / R  # noqa: N806
        net_after_fee = round(x_star - K - variable_rate * x_star, 0)
        warning = (
            f"EOQ result nets less than {CUMULUS_COLLATERAL} FLUX after fees, "
            f"which is not enough to stake a new node. Without staking, there is no "
            f"opportunity cost — the goal is simply to minimize the claim fee percentage. "
            f"Minimum recommended claim: {min_claim} FLUX "
            f"(nets ~{net_after_fee:.0f} FLUX after fees = 1 Cumulus collateral)."
        )

    fee_at_optimal = K + variable_rate * x_star
    fee_pct = (fee_at_optimal / x_star) * 100 if x_star > 0 else 0
    fixed_cost_per_day = K / T_star
    opportunity_cost_per_day = r * R * T_star / 2
    daily_cost = fixed_cost_per_day + opportunity_cost_per_day

    return ClaimResult(
        user_nodes=user_nodes,
        network=network,
        fixed_fee=K,
        variable_rate=variable_rate,
        fees_fetched_at=fees.fetched_at,
        fees_stale_reason=fees.stale_reason,
        earnings=earnings,
        r=r,
        R=R,
        optimal_amount=round(x_star, 1),
        optimal_interval_days=round(T_star, 1),
        fee_at_optimal=round(fee_at_optimal, 1),
        fee_percent_at_optimal=round(fee_pct, 2),
        daily_cost_at_optimal=round(daily_cost, 2),
        fixed_cost_per_day=round(fixed_cost_per_day, 2),
        opportunity_cost_per_day=round(opportunity_cost_per_day, 2),
        below_collateral=below_collateral,
        warning=warning,
    )
