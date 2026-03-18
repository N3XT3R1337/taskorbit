<template>
  <div class="task-detail" v-if="store.currentTask">
    <div class="detail-header">
      <div class="header-left">
        <button class="btn-back" @click="$router.back()">\u2190 Back</button>
        <h2 class="task-name">{{ store.currentTask.name }}</h2>
        <StatusBadge :status="store.currentTask.status" />
      </div>
      <div class="header-actions">
        <button
          class="btn-action btn-retry"
          @click="handleRetry"
          :disabled="!canRetry"
        >
          \u21BB Retry
        </button>
        <button
          class="btn-action btn-revoke"
          @click="handleRevoke"
          :disabled="!canRevoke"
        >
          \u2715 Revoke
        </button>
      </div>
    </div>

    <div class="info-grid">
      <div class="info-item">
        <span class="info-label">Task ID</span>
        <span class="info-value mono">{{ store.currentTask.id }}</span>
      </div>
      <div class="info-item">
        <span class="info-label">Queue</span>
        <span class="info-value">{{ store.currentTask.queue }}</span>
      </div>
      <div class="info-item">
        <span class="info-label">Priority</span>
        <span class="info-value">{{ store.currentTask.priority }}</span>
      </div>
      <div class="info-item">
        <span class="info-label">Worker</span>
        <span class="info-value mono">{{ store.currentTask.worker_id || '\u2014' }}</span>
      </div>
      <div class="info-item">
        <span class="info-label">Created</span>
        <span class="info-value">{{ formatDateTime(store.currentTask.created_at) }}</span>
      </div>
      <div class="info-item">
        <span class="info-label">Started</span>
        <span class="info-value">{{ store.currentTask.started_at ? formatDateTime(store.currentTask.started_at) : '\u2014' }}</span>
      </div>
      <div class="info-item">
        <span class="info-label">Completed</span>
        <span class="info-value">{{ store.currentTask.completed_at ? formatDateTime(store.currentTask.completed_at) : '\u2014' }}</span>
      </div>
      <div class="info-item">
        <span class="info-label">Runtime</span>
        <span class="info-value">{{ store.currentTask.runtime !== null ? store.currentTask.runtime.toFixed(3) + 's' : '\u2014' }}</span>
      </div>
      <div class="info-item">
        <span class="info-label">Retries</span>
        <span class="info-value">{{ store.currentTask.retries }} / {{ store.currentTask.max_retries }}</span>
      </div>
      <div class="info-item" v-if="store.currentTask.eta">
        <span class="info-label">ETA</span>
        <span class="info-value">{{ formatDateTime(store.currentTask.eta) }}</span>
      </div>
      <div class="info-item" v-if="store.currentTask.rate_limit">
        <span class="info-label">Rate Limit</span>
        <span class="info-value">{{ store.currentTask.rate_limit }}</span>
      </div>
    </div>

    <div class="detail-section" v-if="store.currentTask.args.length > 0 || Object.keys(store.currentTask.kwargs).length > 0">
      <h3 class="section-title">Arguments</h3>
      <div class="code-block">
        <div v-if="store.currentTask.args.length > 0" class="arg-group">
          <span class="arg-label">args:</span>
          <pre class="arg-value">{{ JSON.stringify(store.currentTask.args, null, 2) }}</pre>
        </div>
        <div v-if="Object.keys(store.currentTask.kwargs).length > 0" class="arg-group">
          <span class="arg-label">kwargs:</span>
          <pre class="arg-value">{{ JSON.stringify(store.currentTask.kwargs, null, 2) }}</pre>
        </div>
      </div>
    </div>

    <div class="detail-section" v-if="store.currentTask.result !== null && store.currentTask.result !== undefined">
      <h3 class="section-title">Result</h3>
      <div class="code-block">
        <pre>{{ typeof store.currentTask.result === 'object' ? JSON.stringify(store.currentTask.result, null, 2) : String(store.currentTask.result) }}</pre>
      </div>
    </div>

    <div class="detail-section error-section" v-if="store.currentTask.exception">
      <h3 class="section-title">Exception</h3>
      <div class="code-block error-block">
        <pre>{{ store.currentTask.exception }}</pre>
      </div>
    </div>

    <div class="detail-section error-section" v-if="store.currentTask.traceback">
      <h3 class="section-title">Traceback</h3>
      <div class="code-block error-block traceback-block">
        <pre>{{ store.currentTask.traceback }}</pre>
      </div>
    </div>
  </div>

  <div v-else-if="store.loading" class="loading-state">Loading task details...</div>
  <div v-else class="error-state">Task not found</div>
</template>

<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useTasksStore } from '@/stores/tasks'
import { TaskStatus } from '@/types'
import StatusBadge from '@/components/StatusBadge.vue'

const route = useRoute()
const store = useTasksStore()

const canRetry = computed(() => {
  const s = store.currentTask?.status
  return s === TaskStatus.FAILURE || s === TaskStatus.REVOKED
})

const canRevoke = computed(() => {
  const s = store.currentTask?.status
  return s === TaskStatus.PENDING || s === TaskStatus.RECEIVED || s === TaskStatus.STARTED
})

function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString()
}

async function handleRetry() {
  if (store.currentTask) {
    await store.retryTask(store.currentTask.id)
  }
}

async function handleRevoke() {
  if (store.currentTask) {
    await store.revokeTask(store.currentTask.id)
  }
}

onMounted(() => {
  const id = route.params.id as string
  store.fetchTask(id)
})
</script>

<style scoped>
.task-detail {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.detail-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 16px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 16px;
}

.btn-back {
  padding: 6px 12px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s;
}

.btn-back:hover {
  color: var(--text-primary);
  border-color: var(--text-secondary);
}

.task-name {
  font-size: 22px;
  font-weight: 700;
}

.header-actions {
  display: flex;
  gap: 10px;
}

.btn-action {
  padding: 8px 16px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
  transition: all 0.15s;
}

.btn-action:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.btn-retry {
  background: rgba(59, 130, 246, 0.15);
  color: #3b82f6;
  border-color: rgba(59, 130, 246, 0.3);
}

.btn-retry:hover:not(:disabled) {
  background: rgba(59, 130, 246, 0.25);
}

.btn-revoke {
  background: rgba(239, 68, 68, 0.15);
  color: #ef4444;
  border-color: rgba(239, 68, 68, 0.3);
}

.btn-revoke:hover:not(:disabled) {
  background: rgba(239, 68, 68, 0.25);
}

.info-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 16px;
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 12px;
  padding: 24px;
}

.info-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.info-label {
  font-size: 11px;
  text-transform: uppercase;
  color: var(--text-secondary);
  font-weight: 600;
  letter-spacing: 0.5px;
}

.info-value {
  font-size: 14px;
  color: var(--text-primary);
  font-weight: 500;
}

.info-value.mono {
  font-family: 'Courier New', monospace;
  font-size: 13px;
  word-break: break-all;
}

.detail-section {
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 12px;
  padding: 24px;
}

.section-title {
  font-size: 14px;
  font-weight: 600;
  margin-bottom: 16px;
  color: var(--text-primary);
}

.code-block {
  background: var(--bg-primary);
  border: 1px solid var(--border-color);
  border-radius: 8px;
  padding: 16px;
  overflow-x: auto;
}

.code-block pre {
  font-family: 'Courier New', monospace;
  font-size: 13px;
  color: var(--text-primary);
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.error-block {
  border-color: rgba(239, 68, 68, 0.3);
}

.error-block pre {
  color: #fca5a5;
}

.traceback-block {
  max-height: 400px;
  overflow-y: auto;
}

.arg-group {
  margin-bottom: 12px;
}

.arg-group:last-child {
  margin-bottom: 0;
}

.arg-label {
  font-size: 12px;
  color: var(--text-secondary);
  font-weight: 600;
  display: block;
  margin-bottom: 4px;
}

.arg-value {
  margin: 0;
}

.loading-state,
.error-state {
  text-align: center;
  color: var(--text-secondary);
  padding: 60px;
  font-size: 14px;
}
</style>
