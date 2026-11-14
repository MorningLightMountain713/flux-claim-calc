<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import Chart from 'chart.js/auto'

const props = defineProps<{
  result: {
    user_nodes: { cumulus: number; nimbus: number; stratus: number }
    network: { block_reward: number; cumulus_online: number; nimbus_online: number; stratus_online: number }
    fixed_fee: number
    variable_rate: number
    fees_fetched_at: string
    fees_stale_reason: string | null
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
    fixed_cost_per_day: number
    opportunity_cost_per_day: number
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

function timeAgo(iso: string): string {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000))
  if (minutes < 1) return 'moments ago'
  if (minutes < 60) return `${minutes} minute${minutes === 1 ? '' : 's'} ago`
  const hours = Math.round(minutes / 60)
  if (hours < 48) return `${hours} hour${hours === 1 ? '' : 's'} ago`
  const days = Math.round(hours / 24)
  return `${days} days ago`
}

const feesFetchedAt = computed(() =>
  new Date(props.result.fees_fetched_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
)

// Cost-curve chart — only meaningful when we're at the true EOQ optimum
const showChart = computed(() => !props.result.below_collateral && props.result.optimal_interval_days > 0)

const chartData = computed(() => {
  const { fixed_fee: K, r, R, optimal_interval_days: Tstar, daily_cost_at_optimal: Copt } = props.result
  const tMin = Math.max(1, Tstar * 0.25)
  const tMax = Tstar * 2.5
  const steps = 50
  const totalPts: { x: number; y: number }[] = []
  const fixedPts: { x: number; y: number }[] = []
  const oppPts: { x: number; y: number }[] = []
  for (let i = 0; i <= steps; i++) {
    const T = tMin + (tMax - tMin) * (i / steps)
    const f = K / T
    const o = (r * R * T) / 2
    totalPts.push({ x: +T.toFixed(2), y: +(f + o).toFixed(2) })
    fixedPts.push({ x: +T.toFixed(2), y: +f.toFixed(2) })
    oppPts.push({ x: +T.toFixed(2), y: +o.toFixed(2) })
  }
  return {
    datasets: [
      {
        label: 'Total daily cost',
        data: totalPts,
        borderColor: '#2B61D6',
        backgroundColor: 'rgba(43, 97, 214, 0.15)',
        borderWidth: 2.5,
        tension: 0.2,
        pointRadius: 0,
        fill: false,
      },
      {
        label: 'Fixed-fee cost (K / T)',
        data: fixedPts,
        borderColor: '#ff9966',
        borderWidth: 1.5,
        borderDash: [5, 4],
        tension: 0.2,
        pointRadius: 0,
        fill: false,
      },
      {
        label: 'Opportunity cost (r·R·T / 2)',
        data: oppPts,
        borderColor: '#a78bfa',
        borderWidth: 1.5,
        borderDash: [5, 4],
        tension: 0.2,
        pointRadius: 0,
        fill: false,
      },
      {
        label: `Optimum (T* = ${fmt(Tstar, 1)}d)`,
        data: [
          { x: Tstar, y: 0 },
          { x: Tstar, y: Copt },
        ],
        borderColor: '#ffffff',
        borderWidth: 1,
        borderDash: [3, 3],
        pointRadius: [0, 4],
        pointBackgroundColor: '#ffffff',
        fill: false,
      },
    ],
  }
})

const chartOptions = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  parsing: false,
  interaction: { mode: 'nearest', axis: 'x', intersect: false },
  plugins: {
    legend: {
      position: 'bottom',
      labels: { color: '#ccc', font: { size: 11 }, boxWidth: 18, padding: 12 },
    },
    tooltip: {
      callbacks: {
        title: (items: any[]) => `T = ${(+items[0].parsed.x).toFixed(1)} days`,
        label: (ctx: any) => `${ctx.dataset.label}: ${(+ctx.parsed.y).toFixed(2)} FLUX/day`,
      },
    },
  },
  scales: {
    x: {
      type: 'linear',
      title: { display: true, text: 'Days between claims (T)', color: '#888' },
      ticks: { color: '#888', maxTicksLimit: 10 },
      grid: { color: '#2a2a4a' },
    },
    y: {
      title: { display: true, text: 'Daily cost (FLUX/day)', color: '#888' },
      ticks: { color: '#888' },
      grid: { color: '#2a2a4a' },
      beginAtZero: true,
    },
  },
}))

const chartCanvas = ref<HTMLCanvasElement | null>(null)
let chart: Chart | null = null

// The canvas mounts and unmounts with showChart, so the chart is rebuilt
// whenever the canvas, data or options change.
watch(
  [chartCanvas, chartData, chartOptions],
  ([canvas, data, options]) => {
    chart?.destroy()
    chart = canvas ? new Chart(canvas, { type: 'line', data: data as any, options: options as any }) : null
  },
  { flush: 'post' },
)

onBeforeUnmount(() => chart?.destroy())
</script>

<template>
  <div v-if="result.fees_stale_reason" class="card warning-card stale-fees">
    <div class="stale-title">Using fees from {{ timeAgo(result.fees_fetched_at) }}</div>
    <div class="warning-msg">
      {{ result.fees_stale_reason }}. This result uses the last fees fetched ({{ feesFetchedAt }}) and may be
      off if they have changed since.
    </div>
  </div>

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

  <div v-if="showChart" class="card">
    <h3>Cost vs Claim Interval</h3>
    <div class="chart-wrap" style="position: relative; height: 380px;">
      <canvas ref="chartCanvas" />
    </div>
  </div>

  <div v-if="!result.below_collateral" class="card">
    <h3>Why two costs?</h3>
    <p class="explainer">
      Claiming has two costs working against each other. Claim <strong>too often</strong> and
      per-claim fees (bridging, swap) eat your earnings. Claim <strong>too rarely</strong> and
      rewards sit idle in the parallel pool instead of being staked as collateral &mdash; every day
      they wait is a day of missed node earnings. This calculator picks the interval where those
      two costs balance.
    </p>
    <div class="cost-split">
      <div class="cost-item">
        <div class="cost-label">Fixed-fee cost</div>
        <div class="cost-value">{{ fmt(result.fixed_cost_per_day, 2) }} FLUX/day</div>
        <div class="cost-detail">= K / T* ({{ fmt(result.fixed_fee, 0) }} / {{ fmt(result.optimal_interval_days, 1) }})</div>
      </div>
      <div class="cost-balance">&approx;</div>
      <div class="cost-item">
        <div class="cost-label">Opportunity cost</div>
        <div class="cost-value">{{ fmt(result.opportunity_cost_per_day, 2) }} FLUX/day</div>
        <div class="cost-detail">= r &middot; R &middot; T* / 2 (rewards not yet staked)</div>
      </div>
    </div>
    <p class="explainer explainer-muted">
      At the EOQ optimum these two terms are equal &mdash; that's the signature of a balanced
      trade-off. Total: <strong>{{ fmt(result.daily_cost_at_optimal, 2) }} FLUX/day</strong>.
    </p>
  </div>

  <div class="card">
    <h3>Formula (EOQ Model)</h3>
    <div class="formula-box">
      <div>K = <span class="highlight-val">{{ fmt(result.fixed_fee, 0) }}</span> FLUX (fixed claim fee)</div>
      <div>R = <span class="highlight-val">{{ fmt(result.R, 2) }}</span> FLUX/day (your parallel earnings)</div>
      <div>r = <span class="highlight-val">{{ fmt(result.r, 6) }}</span> /day (staking return on Cumulus collateral)</div>
      <br>
      <div>T* = sqrt(2K / (r&middot;R)) = <span class="highlight-val">{{ fmt(result.optimal_interval_days, 1) }}</span> days</div>
      <div>x* = R &times; T* = <span class="highlight-val">{{ fmt(result.optimal_amount, 0) }}</span> FLUX</div>
      <br>
      <div>Daily cost = K/T + r&middot;R&middot;T/2 = <span class="highlight-val">{{ fmt(result.daily_cost_at_optimal, 2) }}</span> FLUX/day</div>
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

<style scoped>
.stale-title {
  color: #f0c040;
  font-weight: 600;
  margin-bottom: 0.4rem;
}

.explainer {
  color: #bbb;
  font-size: 0.9rem;
  line-height: 1.6;
  margin-bottom: 1rem;
}

.explainer strong {
  color: #fff;
  font-weight: 600;
}

.explainer-muted {
  color: #888;
  font-size: 0.85rem;
  margin-top: 1rem;
  margin-bottom: 0;
}

.cost-split {
  display: flex;
  align-items: stretch;
  gap: 0.8rem;
  margin: 0.5rem 0;
}

.cost-item {
  flex: 1;
  background: #12122a;
  border-radius: 10px;
  padding: 1rem;
  text-align: center;
}

.cost-label {
  font-size: 0.75rem;
  color: #888;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-bottom: 0.4rem;
}

.cost-value {
  font-size: 1.3rem;
  font-weight: 700;
  color: var(--flux-blue);
  margin-bottom: 0.3rem;
}

.cost-detail {
  font-size: 0.75rem;
  color: #666;
  font-family: monospace;
}

.cost-balance {
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 1.8rem;
  color: #555;
  padding: 0 0.3rem;
}

.chart-wrap {
  position: relative;
  height: 320px;
}

@media (max-width: 600px) {
  .cost-split {
    flex-direction: column;
    gap: 0.4rem;
  }
  .cost-balance {
    transform: rotate(90deg);
    padding: 0.2rem 0;
  }
}
</style>
