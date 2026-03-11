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

# Block reward shares per tier (per block, per side)
TIER_REWARD_PER_BLOCK = {
    "cumulus": 1.0,
    "nimbus": 3.5,
    "stratus": 9.0,
}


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
    reward_per_block = TIER_REWARD_PER_BLOCK[tier]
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
            reward_per_block=TIER_REWARD_PER_BLOCK[tier],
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
            earnings=earnings,
            r=r,
            R=R,
            optimal_amount=0,
            optimal_interval_days=0,
            fee_at_optimal=0,
            fee_percent_at_optimal=0,
            daily_cost_at_optimal=0,
        )

    # EOQ formula
    T_star = math.sqrt((2 * K) / (r * R))  # noqa: N806
    x_star = R * T_star

    fee_at_optimal = K + variable_rate * x_star
    fee_pct = (fee_at_optimal / x_star) * 100 if x_star > 0 else 0
    daily_cost = (K / T_star) + (r * R * T_star / 2)

    return ClaimResult(
        user_nodes=user_nodes,
        network=network,
        fixed_fee=K,
        variable_rate=variable_rate,
        earnings=earnings,
        r=r,
        R=R,
        optimal_amount=round(x_star, 1),
        optimal_interval_days=round(T_star, 1),
        fee_at_optimal=round(fee_at_optimal, 1),
        fee_percent_at_optimal=round(fee_pct, 2),
        daily_cost_at_optimal=round(daily_cost, 2),
    )
