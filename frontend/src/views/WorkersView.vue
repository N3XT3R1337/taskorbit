<template>
  <div class="workers-view">
    <div class="workers-header">
      <div class="workers-summary">
        <span class="summary-item">
          <span class="summary-count">{{ workers.length }}</span> total
        </span>
        <span class="summary-item online">
          <span class="summary-count">{{ onlineCount }}</span> online
        </span>
        <span class="summary-item offline">
          <span class="summary-count">{{ offlineCount }}</span> offline
        </span>
      </div>
      <button class="btn-refresh" @click="fetchWorkers">\u21BB Refresh</button>
    </div>

    <div v-if="loading" class="loading-state">Loading workers...</div>

    <div class="workers-grid">
      <WorkerCard
        v-for="worker in workers"
        :key="worker.id"
        :worker="worker"
        :expanded="expandedWorker === worker.id"
        @toggle="toggleExpand(worker.id)"
        @scale="handleScale"
      />
    </div>

    <div v-if="!loading && workers.length === 0" class="empty-state">
      No workers registered
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import type { WorkerInfo } from '@/types'
import { getWorkers, scaleWorker } from '@/api/client'
import WorkerCard from '@/components/WorkerCard.vue'

const workers = ref<WorkerInfo[]>([])
const loading = ref(false)
const expandedWorker = ref<string | null>(null)
let pollInterval: ReturnType<typeof setInterval> | null = null

const onlineCount = computed(() => workers.value.filter(w => w.status === 'online').length)
const offlineCount = computed(() => workers.value.filter(w => w.status === 'offline').length)

async function fetchWorkers() {
  loading.value = true
  try {
    workers.value = await getWorkers()
  } catch {
    workers.value = []
  } finally {
    loading.value = false
  }
}

function toggleExpand(id: string) {
  expandedWorker.value = expandedWorker.value === id ? null : id
}

async function handleScale(id: string, concurrency: number) {
  try {
    await scaleWorker(id, concurrency)
    await fetchWorkers()
  } catch {
  }
}

onMounted(() => {
  fetchWorkers()
  pollInterval = setInterval(fetchWorkers, 5000)
})

onUnmounted(() => {
  if (pollInterval) clearInterval(pollInterval)
})
</script>

<style scoped>
.workers-view {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.workers-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.workers-summary {
  display: flex;
  gap: 24px;
}

.summary-item {
  font-size: 14px;
  color: var(--text-secondary);
}

.summary-item .summary-count {
  font-size: 20px;
  font-weight: 700;
  color: var(--text-primary);
  margin-right: 4px;
}

.summary-item.online .summary-count {
  color: var(--status-success);
}

.summary-item.offline .summary-count {
  color: var(--text-secondary);
}

.btn-refresh {
  padding: 8px 16px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: var(--card-bg);
  color: var(--text-primary);
  font-size: 13px;
  cursor: pointer;
  font-weight: 500;
  transition: background 0.15s;
}

.btn-refresh:hover {
  background: var(--bg-tertiary);
}

.workers-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 20px;
}

.loading-state {
  text-align: center;
  color: var(--text-secondary);
  padding: 40px;
  font-size: 14px;
}

.empty-state {
  text-align: center;
  color: var(--text-secondary);
  padding: 60px;
  font-size: 14px;
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 12px;
}
</style>
