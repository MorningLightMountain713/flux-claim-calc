<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  result: {
    user_nodes: { cumulus: number; nimbus: number; stratus: number }
    network: { block_reward: number; cumulus_online: number; nimbus_online: number; stratus_online: number }
    fixed_fee: number
    variable_rate: number
    earnings: {
      tiers: Array<{
        tier: string
        reward_per_block: number
        nodes_online: number
        daily_per_node_per_side: number
        daily_per_node_total: number
      }>
      total_daily_parallel: number
    }
    r: number
    R: number
    optimal_amount: number
    optimal_interval_days: number
    fee_at_optimal: number
    fee_percent_at_optimal: number
    daily_cost_at_optimal: number
    below_collateral: boolean
    warning: string | null
  }
}>()

const totalNodes = computed(() =>
  props.result.user_nodes.cumulus + props.result.user_nodes.nimbus + props.result.user_nodes.stratus
)

function fmt(n: number, decimals = 1): string {
  return n.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
}

function tierLabel(tier: string): string {
  return tier.charAt(0).toUpperCase() + tier.slice(1)
}

function tierCount(tier: string): number {
  const t = tier.toLowerCase()
  if (t === 'cumulus') return props.result.user_nodes.cumulus
  if (t === 'nimbus') return props.result.user_nodes.nimbus
  if (t === 'stratus') return props.result.user_nodes.stratus
  return 0
}
</script>

<template>
  <div v-if="result.warning" class="card warning-card">
    <div class="warning-msg">{{ result.warning }}</div>
  </div>

  <div class="card">
    <h3>{{ result.below_collateral ? 'Minimum Recommended Claim' : 'Optimal Claim Strategy' }}</h3>
    <div class="results-grid">
      <div class="result-item highlight">
        <div class="value">{{ fmt(result.optimal_amount, 0) }}</div>
        <div class="label">Optimal Claim (FLUX)</div>
      </div>
      <div class="result-item highlight">
        <div class="value">{{ fmt(result.optimal_interval_days, 0) }}</div>
        <div class="label">Days Between Claims</div>
      </div>
      <div class="result-item">
        <div class="value">{{ fmt(result.fee_at_optimal, 0) }}</div>
        <div class="label">Fee at Optimal</div>
      </div>
      <div class="result-item">
        <div class="value">{{ result.fee_percent_at_optimal }}%</div>
        <div class="label">Fee Percentage</div>
      </div>
    </div>
  </div>

  <div class="card">
    <h3>Earnings Breakdown</h3>
    <table class="earnings-table">
      <thead>
        <tr>
          <th>Tier</th>
          <th>Your Nodes</th>
          <th>Network</th>
          <th>/Node/Day</th>
          <th>Your Daily (Parallel)</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="tier in result.earnings.tiers" :key="tier.tier">
          <td>{{ tierLabel(tier.tier) }}</td>
          <td>{{ tierCount(tier.tier) }}</td>
          <td>{{ tier.nodes_online.toLocaleString() }}</td>
          <td>{{ fmt(tier.daily_per_node_per_side, 3) }}</td>
          <td>{{ fmt(tier.daily_per_node_per_side * tierCount(tier.tier), 2) }}</td>
        </tr>
        <tr class="total-row">
          <td>Total</td>
          <td>{{ totalNodes }}</td>
          <td></td>
          <td></td>
          <td>{{ fmt(result.R, 2) }} /day</td>
        </tr>
      </tbody>
    </table>
  </div>

  <div class="card">
    <h3>Formula (EOQ Model)</h3>
    <div class="formula-box">
      <div>K = <span class="highlight-val">{{ fmt(result.fixed_fee, 0) }}</span> FLUX (fixed claim fee)</div>
      <div>R = <span class="highlight-val">{{ fmt(result.R, 2) }}</span> FLUX/day (your parallel earnings)</div>
      <div>r = <span class="highlight-val">{{ fmt(result.r, 6) }}</span> (daily return per FLUX staked)</div>
      <br>
      <div>T* = sqrt(2K / (r&middot;R)) = <span class="highlight-val">{{ fmt(result.optimal_interval_days, 1) }}</span> days</div>
      <div>x* = R &times; T* = <span class="highlight-val">{{ fmt(result.optimal_amount, 0) }}</span> FLUX</div>
      <br>
      <div>Daily cost at optimum: <span class="highlight-val">{{ fmt(result.daily_cost_at_optimal, 2) }}</span> FLUX/day</div>
    </div>
  </div>

  <div class="card">
    <h3>Network Stats</h3>
    <div class="results-grid">
      <div class="result-item">
        <div class="value">{{ result.network.block_reward }}</div>
        <div class="label">Block Reward</div>
      </div>
      <div class="result-item">
        <div class="value">{{ result.network.cumulus_online.toLocaleString() }}</div>
        <div class="label">Cumulus Online</div>
      </div>
      <div class="result-item">
        <div class="value">{{ result.network.nimbus_online.toLocaleString() }}</div>
        <div class="label">Nimbus Online</div>
      </div>
      <div class="result-item">
        <div class="value">{{ result.network.stratus_online.toLocaleString() }}</div>
        <div class="label">Stratus Online</div>
      </div>
    </div>
  </div>
</template>
