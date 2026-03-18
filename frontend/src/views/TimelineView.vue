<template>
  <div class="timeline-view">
    <div class="timeline-controls">
      <div class="time-range-selector">
        <button
          v-for="range in timeRanges"
          :key="range.value"
          class="range-btn"
          :class="{ active: selectedRange === range.value }"
          @click="selectRange(range.value)"
        >
          {{ range.label }}
        </button>
      </div>
      <div class="timeline-actions">
        <button class="btn-scroll-now" @click="scrollToNow">\u25BA Now</button>
        <button class="btn-refresh" @click="fetchTimeline">\u21BB Refresh</button>
      </div>
    </div>

    <div class="timeline-legend">
      <div class="legend-item">
        <span class="legend-dot" style="background: #10b981;"></span>
        <span>Success</span>
      </div>
      <div class="legend-item">
        <span class="legend-dot" style="background: #ef4444;"></span>
        <span>Failure</span>
      </div>
      <div class="legend-item">
        <span class="legend-dot" style="background: #3b82f6;"></span>
        <span>Running</span>
      </div>
      <div class="legend-item">
        <span class="legend-dot" style="background: #6b7280;"></span>
        <span>Pending</span>
      </div>
      <div class="legend-item">
        <span class="legend-dot" style="background: #f59e0b;"></span>
        <span>Retry</span>
      </div>
    </div>

    <div v-if="loading" class="loading-state">Loading timeline...</div>

    <div class="gantt-wrapper" v-else-if="events.length > 0">
      <GanttChart
        :events="events"
        :height="ganttHeight"
      />
    </div>

    <div v-else class="empty-state">
      No timeline events in the selected range
    </div>

    <div class="timeline-stats" v-if="events.length > 0">
      <div class="timeline-stat">
        <span class="stat-label">Events</span>
        <span class="stat-value">{{ events.length }}</span>
      </div>
      <div class="timeline-stat">
        <span class="stat-label">Workers</span>
        <span class="stat-value">{{ uniqueWorkers }}</span>
      </div>
      <div class="timeline-stat">
        <span class="stat-label">Success</span>
        <span class="stat-value success-value">{{ successCount }}</span>
      </div>
      <div class="timeline-stat">
        <span class="stat-label">Failures</span>
        <span class="stat-value failure-value">{{ failureCount }}</span>
      </div>
      <div class="timeline-stat">
        <span class="stat-label">Running</span>
        <span class="stat-value running-value">{{ runningCount }}</span>
      </div>
      <div class="timeline-stat">
        <span class="stat-label">Avg Duration</span>
        <span class="stat-value">{{ avgDuration }}</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import type { TimelineEvent } from '@/types'
import { TaskStatus } from '@/types'
import { getTimeline } from '@/api/client'
import GanttChart from '@/components/GanttChart.vue'

const events = ref<TimelineEvent[]>([])
const loading = ref(false)
const selectedRange = ref(5)
let pollInterval: ReturnType<typeof setInterval> | null = null

const timeRanges = [
  { label: '5 min', value: 5 },
  { label: '15 min', value: 15 },
  { label: '1 hour', value: 60 },
  { label: '6 hours', value: 360 }
]

const uniqueWorkers = computed(() => new Set(events.value.map(e => e.worker_id)).size)
const successCount = computed(() => events.value.filter(e => e.status === TaskStatus.SUCCESS).length)
const failureCount = computed(() => events.value.filter(e => e.status === TaskStatus.FAILURE).length)
const runningCount = computed(() => events.value.filter(e => e.status === TaskStatus.STARTED).length)

const ganttHeight = computed(() => {
  const workers = new Set(events.value.map(e => e.worker_id)).size
  return Math.max(300, workers * 60 + 100)
})

const avgDuration = computed(() => {
  const completed = events.value.filter(e => e.end_time)
  if (completed.length === 0) return '\u2014'
  const total = completed.reduce((sum, e) => {
    return sum + (new Date(e.end_time!).getTime() - new Date(e.start_time).getTime())
  }, 0)
  const avg = total / completed.length
  if (avg < 1000) return avg.toFixed(0) + 'ms'
  return (avg / 1000).toFixed(2) + 's'
})

async function fetchTimeline() {
  loading.value = true
  try {
    const now = new Date()
    const from = new Date(now.getTime() - selectedRange.value * 60 * 1000)
    events.value = await getTimeline(from.toISOString(), now.toISOString())
  } catch {
    events.value = []
  } finally {
    loading.value = false
  }
}

function selectRange(minutes: number) {
  selectedRange.value = minutes
  fetchTimeline()
}

function scrollToNow() {
  fetchTimeline()
}

onMounted(() => {
  fetchTimeline()
  pollInterval = setInterval(fetchTimeline, 5000)
})

onUnmounted(() => {
  if (pollInterval) clearInterval(pollInterval)
})
</script>

<style scoped>
.timeline-view {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.timeline-controls {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.time-range-selector {
  display: flex;
  gap: 4px;
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 8px;
  padding: 4px;
}

.range-btn {
  padding: 6px 16px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 13px;
  cursor: pointer;
  font-weight: 500;
  transition: all 0.15s;
}

.range-btn:hover {
  color: var(--text-primary);
  background: var(--bg-tertiary);
}

.range-btn.active {
  background: var(--accent-color);
  color: white;
}

.timeline-actions {
  display: flex;
  gap: 8px;
}

.btn-scroll-now,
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

.btn-scroll-now:hover,
.btn-refresh:hover {
  background: var(--bg-tertiary);
}

.timeline-legend {
  display: flex;
  gap: 20px;
  padding: 12px 16px;
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 8px;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--text-secondary);
}

.legend-dot {
  width: 10px;
  height: 10px;
  border-radius: 3px;
}

.gantt-wrapper {
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 12px;
  padding: 20px;
  overflow-x: auto;
}

.loading-state,
.empty-state {
  text-align: center;
  color: var(--text-secondary);
  padding: 60px;
  font-size: 14px;
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 12px;
}

.timeline-stats {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 16px;
}

.timeline-stat {
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 10px;
  padding: 16px;
  text-align: center;
}

.stat-label {
  display: block;
  font-size: 11px;
  text-transform: uppercase;
  color: var(--text-secondary);
  font-weight: 600;
  letter-spacing: 0.5px;
  margin-bottom: 6px;
}

.stat-value {
  display: block;
  font-size: 22px;
  font-weight: 700;
  color: var(--text-primary);
}

.success-value { color: var(--status-success); }
.failure-value { color: var(--status-failure); }
.running-value { color: var(--status-running); }

@media (max-width: 900px) {
  .timeline-stats { grid-template-columns: repeat(3, 1fr); }
}
</style>
