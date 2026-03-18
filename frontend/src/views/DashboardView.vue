<template>
  <div class="dashboard">
    <div v-if="store.error" class="error-banner">
      {{ store.error }}
    </div>

    <div class="stats-row">
      <StatCard
        title="Total Tasks"
        :value="store.stats?.total_tasks ?? 0"
        icon="\u2211"
        :trend="2.4"
      />
      <StatCard
        title="Active Tasks"
        :value="store.stats?.active_tasks ?? 0"
        icon="\u26A1"
      />
      <StatCard
        title="Success Rate"
        :value="successRate"
        icon="\u2713"
        suffix="%"
        :trend="0.8"
      />
      <StatCard
        title="Avg Runtime"
        :value="store.stats?.avg_runtime ?? 0"
        icon="\u23F1"
        suffix="s"
      />
    </div>

    <div class="charts-row">
      <QueueChart :queues="store.queues" />
      <ThroughputChart :data-points="throughputData" :labels="throughputLabels" />
    </div>

    <div class="bottom-row">
      <div class="workers-section">
        <h3 class="section-title">Active Workers</h3>
        <div class="workers-compact">
          <div
            v-for="worker in store.workers"
            :key="worker.id"
            class="worker-compact-card"
          >
            <div class="worker-dot" :class="workerDotClass(worker.status)"></div>
            <div class="worker-compact-info">
              <span class="worker-compact-name">{{ worker.hostname }}</span>
              <span class="worker-compact-tasks">{{ worker.active_tasks }} active</span>
            </div>
            <div class="worker-compact-stats">
              <span class="compact-completed">{{ worker.completed_tasks }}</span>
              <span class="compact-label">done</span>
            </div>
          </div>
          <div v-if="store.workers.length === 0" class="empty-state">
            No active workers
          </div>
        </div>
      </div>

      <div class="recent-tasks-section">
        <h3 class="section-title">Recent Tasks</h3>
        <div class="recent-tasks-list">
          <div
            v-for="task in store.recentTasks"
            :key="task.id"
            class="recent-task-item"
            @click="goToTask(task.id)"
          >
            <StatusBadge :status="task.status" />
            <span class="recent-task-name">{{ task.name }}</span>
            <span class="recent-task-queue">{{ task.queue }}</span>
            <span class="recent-task-time">{{ formatTime(task.created_at) }}</span>
          </div>
          <div v-if="store.recentTasks.length === 0" class="empty-state">
            No recent tasks
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useDashboardStore } from '@/stores/dashboard'
import StatCard from '@/components/StatCard.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import QueueChart from '@/components/QueueChart.vue'
import ThroughputChart from '@/components/ThroughputChart.vue'

const store = useDashboardStore()
const router = useRouter()

const throughputHistory = ref<number[]>([])
const throughputTimeLabels = ref<string[]>([])

const successRate = computed(() => {
  if (!store.stats || store.stats.total_tasks === 0) return 0
  return (store.stats.completed_tasks / store.stats.total_tasks) * 100
})

const throughputData = computed(() => {
  if (throughputHistory.value.length === 0) {
    return Array(20).fill(0)
  }
  return throughputHistory.value
})

const throughputLabels = computed(() => {
  if (throughputTimeLabels.value.length === 0) {
    return Array(20).fill('')
  }
  return throughputTimeLabels.value
})

let throughputInterval: ReturnType<typeof setInterval> | null = null

function updateThroughput() {
  if (store.stats) {
    throughputHistory.value.push(store.stats.tasks_per_second)
    throughputTimeLabels.value.push(new Date().toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' }))
    if (throughputHistory.value.length > 30) {
      throughputHistory.value.shift()
      throughputTimeLabels.value.shift()
    }
  }
}

function workerDotClass(status: string) {
  return {
    'dot-online': status === 'online',
    'dot-offline': status === 'offline',
    'dot-busy': status === 'busy'
  }
}

function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

function goToTask(id: string) {
  router.push(`/tasks/${id}`)
}

onMounted(() => {
  store.startPolling()
  throughputInterval = setInterval(updateThroughput, 3000)
})

onUnmounted(() => {
  store.stopPolling()
  if (throughputInterval) clearInterval(throughputInterval)
})
</script>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.error-banner {
  background: rgba(239, 68, 68, 0.15);
  border: 1px solid rgba(239, 68, 68, 0.3);
  color: #fca5a5;
  padding: 12px 20px;
  border-radius: 8px;
  font-size: 14px;
}

.stats-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 20px;
}

.charts-row {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 20px;
}

.bottom-row {
  display: grid;
  grid-template-columns: 1fr 2fr;
  gap: 20px;
}

.section-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
  margin-bottom: 16px;
}

.workers-section {
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 12px;
  padding: 20px;
}

.workers-compact {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.worker-compact-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--bg-primary);
  transition: background 0.15s;
}

.worker-compact-card:hover {
  background: var(--bg-tertiary);
}

.worker-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.dot-online { background: #10b981; box-shadow: 0 0 6px rgba(16, 185, 129, 0.5); }
.dot-offline { background: #6b7280; }
.dot-busy { background: #f59e0b; box-shadow: 0 0 6px rgba(245, 158, 11, 0.5); }

.worker-compact-info {
  flex: 1;
  display: flex;
  flex-direction: column;
}

.worker-compact-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}

.worker-compact-tasks {
  font-size: 11px;
  color: var(--text-secondary);
}

.worker-compact-stats {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}

.compact-completed {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-primary);
}

.compact-label {
  font-size: 10px;
  color: var(--text-secondary);
  text-transform: uppercase;
}

.recent-tasks-section {
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 12px;
  padding: 20px;
}

.recent-tasks-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.recent-task-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.15s;
}

.recent-task-item:hover {
  background: var(--bg-primary);
}

.recent-task-name {
  flex: 1;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.recent-task-queue {
  font-size: 11px;
  color: var(--text-secondary);
  background: var(--bg-tertiary);
  padding: 2px 8px;
  border-radius: 4px;
}

.recent-task-time {
  font-size: 12px;
  color: var(--text-secondary);
  white-space: nowrap;
}

.empty-state {
  text-align: center;
  color: var(--text-secondary);
  padding: 24px;
  font-size: 13px;
}

@media (max-width: 1200px) {
  .stats-row { grid-template-columns: repeat(2, 1fr); }
  .bottom-row { grid-template-columns: 1fr; }
}

@media (max-width: 768px) {
  .stats-row { grid-template-columns: 1fr; }
  .charts-row { grid-template-columns: 1fr; }
}
</style>
