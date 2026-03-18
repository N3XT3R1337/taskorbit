<template>
  <div class="worker-card" :class="{ expanded }" @click="$emit('toggle')">
    <div class="worker-header">
      <div class="worker-status-dot" :class="statusDotClass"></div>
      <div class="worker-info">
        <span class="worker-hostname">{{ worker.hostname }}</span>
        <span class="worker-pid">PID: {{ worker.pid }}</span>
      </div>
      <span class="worker-status-text">{{ worker.status }}</span>
    </div>
    <div class="worker-metrics">
      <div class="metric">
        <span class="metric-label">Active</span>
        <span class="metric-value">{{ worker.active_tasks }}</span>
      </div>
      <div class="metric">
        <span class="metric-label">Completed</span>
        <span class="metric-value">{{ worker.completed_tasks }}</span>
      </div>
      <div class="metric">
        <span class="metric-label">Failed</span>
        <span class="metric-value fail-count">{{ worker.failed_tasks }}</span>
      </div>
    </div>
    <div class="worker-bars">
      <div class="bar-group">
        <span class="bar-label">CPU</span>
        <div class="bar-track">
          <div class="bar-fill bar-cpu" :style="{ width: worker.cpu_usage + '%' }"></div>
        </div>
        <span class="bar-value">{{ worker.cpu_usage.toFixed(0) }}%</span>
      </div>
      <div class="bar-group">
        <span class="bar-label">MEM</span>
        <div class="bar-track">
          <div class="bar-fill bar-mem" :style="{ width: worker.memory_usage + '%' }"></div>
        </div>
        <span class="bar-value">{{ worker.memory_usage.toFixed(0) }}%</span>
      </div>
    </div>
    <div v-if="expanded" class="worker-details">
      <div class="detail-row">
        <span>ID</span><span>{{ worker.id }}</span>
      </div>
      <div class="detail-row">
        <span>Concurrency</span><span>{{ worker.concurrency }}</span>
      </div>
      <div class="detail-row">
        <span>Uptime</span><span>{{ formatUptime(worker.uptime) }}</span>
      </div>
      <div class="detail-row">
        <span>Last Heartbeat</span><span>{{ formatTime(worker.last_heartbeat) }}</span>
      </div>
      <div class="detail-row">
        <span>Queues</span><span>{{ worker.queues.join(', ') }}</span>
      </div>
      <div class="worker-actions">
        <button class="btn btn-sm" @click.stop="$emit('scale', worker.id, worker.concurrency + 1)">
          \u25B2 Scale Up
        </button>
        <button class="btn btn-sm btn-danger" @click.stop="$emit('scale', worker.id, Math.max(1, worker.concurrency - 1))">
          \u25BC Scale Down
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { WorkerInfo } from '@/types'

const props = defineProps<{
  worker: WorkerInfo
  expanded: boolean
}>()

defineEmits<{
  toggle: []
  scale: [id: string, concurrency: number]
}>()

const statusDotClass = computed(() => ({
  'dot-online': props.worker.status === 'online',
  'dot-offline': props.worker.status === 'offline',
  'dot-busy': props.worker.status === 'busy'
}))

function formatUptime(seconds: number): string {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  return `${h}h ${m}m`
}

function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString()
}
</script>

<style scoped>
.worker-card {
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 12px;
  padding: 20px;
  cursor: pointer;
  transition: transform 0.2s, box-shadow 0.2s;
}

.worker-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.3);
}

.worker-card.expanded {
  border-color: var(--accent-color);
}

.worker-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}

.worker-status-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;
}

.dot-online { background: #10b981; box-shadow: 0 0 8px rgba(16, 185, 129, 0.5); }
.dot-offline { background: #6b7280; }
.dot-busy { background: #f59e0b; box-shadow: 0 0 8px rgba(245, 158, 11, 0.5); }

.worker-info {
  flex: 1;
  display: flex;
  flex-direction: column;
}

.worker-hostname {
  font-weight: 600;
  color: var(--text-primary);
  font-size: 15px;
}

.worker-pid {
  font-size: 12px;
  color: var(--text-secondary);
}

.worker-status-text {
  font-size: 12px;
  text-transform: uppercase;
  color: var(--text-secondary);
  font-weight: 600;
}

.worker-metrics {
  display: flex;
  gap: 20px;
  margin-bottom: 16px;
}

.metric {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.metric-label {
  font-size: 11px;
  color: var(--text-secondary);
  text-transform: uppercase;
}

.metric-value {
  font-size: 18px;
  font-weight: 700;
  color: var(--text-primary);
}

.fail-count {
  color: var(--status-failure);
}

.worker-bars {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.bar-group {
  display: flex;
  align-items: center;
  gap: 8px;
}

.bar-label {
  font-size: 11px;
  color: var(--text-secondary);
  width: 30px;
  text-transform: uppercase;
  font-weight: 600;
}

.bar-track {
  flex: 1;
  height: 6px;
  background: var(--bg-tertiary);
  border-radius: 3px;
  overflow: hidden;
}

.bar-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 0.5s ease;
}

.bar-cpu { background: linear-gradient(90deg, #3b82f6, #8b5cf6); }
.bar-mem { background: linear-gradient(90deg, #10b981, #f59e0b); }

.bar-value {
  font-size: 12px;
  color: var(--text-secondary);
  width: 36px;
  text-align: right;
}

.worker-details {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--border-color);
}

.detail-row {
  display: flex;
  justify-content: space-between;
  padding: 6px 0;
  font-size: 13px;
}

.detail-row span:first-child {
  color: var(--text-secondary);
}

.detail-row span:last-child {
  color: var(--text-primary);
  font-weight: 500;
}

.worker-actions {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}

.btn {
  padding: 6px 14px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--bg-tertiary);
  color: var(--text-primary);
  font-size: 12px;
  cursor: pointer;
  font-weight: 600;
  transition: background 0.2s;
}

.btn:hover {
  background: var(--accent-bg);
}

.btn-danger:hover {
  background: rgba(239, 68, 68, 0.2);
  border-color: #ef4444;
}

.btn-sm {
  padding: 4px 10px;
  font-size: 11px;
}
</style>
