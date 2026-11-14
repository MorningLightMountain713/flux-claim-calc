<script setup lang="ts">
import { ref, watch } from 'vue'
import ClaimResults from './components/ClaimResults.vue'

interface ClaimResponse {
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

const appVersion = import.meta.env.VITE_APP_VERSION ?? 'dev'
const mode = ref<'sliders' | 'address'>('sliders')
const cumulus = ref(0)
const nimbus = ref(0)
const stratus = ref(0)
const address = ref('')
const result = ref<ClaimResponse | null>(null)
const loading = ref(false)
const error = ref<{ title: string; message: string } | null>(null)

/** An API failure: `title` is a short heading (empty when the message stands alone), `message` the explanation. */
class ApiError extends Error {
  title: string

  constructor(title: string, message: string) {
    super(message)
    this.title = title
  }
}

function errorTitle(status: number): string {
  if (status === 404) return ''
  if (status === 502) return 'A data source is down'
  return 'Something went wrong'
}

function showError(e: unknown) {
  error.value = e instanceof ApiError
    ? { title: e.title, message: e.message }
    : { title: 'Something went wrong', message: String((e as Error)?.message ?? e) }
}

/** Fetch a calculator endpoint, throwing an Error whose message is the server's explanation. */
async function apiFetch(input: string, init?: RequestInit): Promise<ClaimResponse> {
  let resp: Response
  try {
    resp = await fetch(input, init)
  } catch {
    throw new ApiError("Can't reach the calculator", 'Check your connection and try again.')
  }
  if (resp.ok) return resp.json()

  let detail = ''
  try {
    const body = await resp.json()
    if (typeof body?.detail === 'string') detail = body.detail
  } catch {
    // Non-JSON error body (e.g. a proxy page): fall back to the status line.
  }
  throw new ApiError(errorTitle(resp.status), detail || `Server error: ${resp.status} ${resp.statusText}`.trim())
}

let debounceTimer: ReturnType<typeof setTimeout> | null = null

function debounceCalc() {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => calculateManual(), 300)
}

watch([cumulus, nimbus, stratus], () => {
  if (mode.value === 'sliders') {
    debounceCalc()
  }
})

async function calculateManual() {
  if (cumulus.value === 0 && nimbus.value === 0 && stratus.value === 0) {
    result.value = null
    return
  }
  loading.value = true
  error.value = null
  try {
    result.value = await apiFetch('/api/calculate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        cumulus: cumulus.value,
        nimbus: nimbus.value,
        stratus: stratus.value,
      }),
    })
  } catch (e) {
    showError(e)
    result.value = null
  } finally {
    loading.value = false
  }
}

async function lookupAddress() {
  if (!address.value.trim()) return
  loading.value = true
  error.value = null
  try {
    const data = await apiFetch(`/api/calculate/${encodeURIComponent(address.value.trim())}`)
    result.value = data
    // Sync sliders with looked-up values
    cumulus.value = data.user_nodes.cumulus
    nimbus.value = data.user_nodes.nimbus
    stratus.value = data.user_nodes.stratus
  } catch (e) {
    showError(e)
    result.value = null
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <h1>Flux Claim Calculator</h1>
  <h2>Optimal parallel mining claim timing</h2>

  <div class="card">
    <div class="input-mode-toggle">
      <button :class="{ active: mode === 'sliders' }" @click="mode = 'sliders'">
        Manual Input
      </button>
      <button :class="{ active: mode === 'address' }" @click="mode = 'address'">
        Wallet Lookup
      </button>
    </div>

    <template v-if="mode === 'sliders'">
      <div class="slider-group">
        <div class="slider-label">
          <span>Cumulus Nodes</span>
          <span class="count">{{ cumulus }}</span>
        </div>
        <input v-model.number="cumulus" class="range" type="range" min="0" max="200" step="1"
          :style="{ '--fill': `${(cumulus / 200) * 100}%` }" />
      </div>

      <div class="slider-group">
        <div class="slider-label">
          <span>Nimbus Nodes</span>
          <span class="count">{{ nimbus }}</span>
        </div>
        <input v-model.number="nimbus" class="range" type="range" min="0" max="50" step="1"
          :style="{ '--fill': `${(nimbus / 50) * 100}%` }" />
      </div>

      <div class="slider-group">
        <div class="slider-label">
          <span>Stratus Nodes</span>
          <span class="count">{{ stratus }}</span>
        </div>
        <input v-model.number="stratus" class="range" type="range" min="0" max="20" step="1"
          :style="{ '--fill': `${(stratus / 20) * 100}%` }" />
      </div>
    </template>

    <template v-else>
      <input
        v-model="address"
        class="address-input"
        placeholder="t1... or t3... wallet address"
        @keyup.enter="lookupAddress"
      />
      <button class="lookup-btn" :disabled="loading || !address.trim()" @click="lookupAddress">
        {{ loading ? 'Looking up...' : 'Lookup Nodes' }}
      </button>
    </template>
  </div>

  <div v-if="error" class="card error-card" role="alert">
    <div v-if="error.title" class="error-title">{{ error.title }}</div>
    <div class="error-msg">{{ error.message }}</div>
  </div>
  <div v-if="loading && mode === 'sliders'" class="loading">Calculating...</div>

  <ClaimResults v-if="result" :result="result" />

  <footer class="app-version">{{ appVersion }}</footer>
</template>
