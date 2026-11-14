from datetime import datetime

from pydantic import BaseModel, Field


class NodeCounts(BaseModel):
    cumulus: int = Field(0, ge=0, description="Number of Cumulus nodes")
    nimbus: int = Field(0, ge=0, description="Number of Nimbus nodes")
    stratus: int = Field(0, ge=0, description="Number of Stratus nodes")


class NetworkStats(BaseModel):
    block_reward: float = Field(description="Total block reward (miner field)")
    blocks_per_day: int = Field(2880, description="Blocks per day (30s block time)")
    cumulus_online: int = Field(description="Total Cumulus nodes on the network")
    nimbus_online: int = Field(description="Total Nimbus nodes on the network")
    stratus_online: int = Field(description="Total Stratus nodes on the network")


class ChainFees(BaseModel):
    mining: dict[str, float] = Field(description="Per-chain mining fees (FLUX)")
    swap: dict[str, float] = Field(description="Per-chain swap fees (FLUX)")
    swap_percentage: float = Field(description="Swap percentage (e.g. 0.005)")
    swap_premium: float = Field(description="Swap premium percentage (e.g. 0.0004)")
    swap_main_fee: float = Field(description="Flat fee for receiving on main chain")
    fetched_at: datetime = Field(description="When these fees were fetched from Fusion")
    stale_reason: str | None = Field(None, description="Why current fees are unavailable; set when these are old fees")


class TierEarnings(BaseModel):
    tier: str
    reward_per_block: float
    nodes_online: int
    daily_per_node_per_side: float
    daily_per_node_total: float


class EarningsBreakdown(BaseModel):
    tiers: list[TierEarnings]
    total_daily_parallel: float = Field(description="Total daily parallel earnings (R)")


class ClaimResult(BaseModel):
    # Inputs
    user_nodes: NodeCounts
    network: NetworkStats
    fixed_fee: float = Field(description="Total fixed fee K (mining + swap fees)")
    variable_rate: float = Field(description="Variable fee rate (e.g. 0.0054)")
    fees_fetched_at: datetime = Field(description="When the fees used were fetched from Fusion")
    fees_stale_reason: str | None = Field(
        None, description="Why current fees are unavailable; set when the result uses old fees"
    )

    # Earnings
    earnings: EarningsBreakdown

    # EOQ results
    r: float = Field(description="Daily return per FLUX staked")
    R: float = Field(description="Daily parallel accumulation rate (FLUX/day)")
    optimal_amount: float = Field(description="Optimal claim amount x* (FLUX)")
    optimal_interval_days: float = Field(description="Optimal interval T* (days)")
    fee_at_optimal: float = Field(description="Fee at optimal claim amount")
    fee_percent_at_optimal: float = Field(description="Fee % at optimal claim amount")
    daily_cost_at_optimal: float = Field(description="Total daily cost at optimum")
    fixed_cost_per_day: float = Field(description="Fixed-fee component of daily cost (K/T*)")
    opportunity_cost_per_day: float = Field(description="Opportunity cost component of daily cost (r·R·T*/2)")
    below_collateral: bool = Field(False, description="True if EOQ result was below min collateral")
    warning: str | None = Field(None, description="Warning message if applicable")


class ManualCalcRequest(BaseModel):
    cumulus: int = Field(0, ge=0)
    nimbus: int = Field(0, ge=0)
    stratus: int = Field(0, ge=0)
