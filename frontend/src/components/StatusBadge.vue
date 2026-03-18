<template>
  <span class="status-badge" :class="statusClass">{{ status }}</span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { TaskStatus } from '@/types'

const props = defineProps<{
  status: TaskStatus | string
}>()

const statusClass = computed(() => {
  switch (props.status) {
    case TaskStatus.SUCCESS: return 'badge-success'
    case TaskStatus.FAILURE: return 'badge-failure'
    case TaskStatus.STARTED: return 'badge-running'
    case TaskStatus.PENDING: return 'badge-pending'
    case TaskStatus.RECEIVED: return 'badge-received'
    case TaskStatus.RETRY: return 'badge-retry'
    case TaskStatus.REVOKED: return 'badge-revoked'
    case TaskStatus.REJECTED: return 'badge-rejected'
    default: return 'badge-pending'
  }
})
</script>

<style scoped>
.status-badge {
  display: inline-block;
  padding: 4px 10px;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  white-space: nowrap;
}

.badge-success {
  background: rgba(16, 185, 129, 0.15);
  color: #10b981;
}

.badge-failure {
  background: rgba(239, 68, 68, 0.15);
  color: #ef4444;
}

.badge-running {
  background: rgba(59, 130, 246, 0.15);
  color: #3b82f6;
}

.badge-pending {
  background: rgba(156, 163, 175, 0.15);
  color: #9ca3af;
}

.badge-received {
  background: rgba(139, 92, 246, 0.15);
  color: #8b5cf6;
}

.badge-retry {
  background: rgba(245, 158, 11, 0.15);
  color: #f59e0b;
}

.badge-revoked {
  background: rgba(239, 68, 68, 0.1);
  color: #f87171;
}

.badge-rejected {
  background: rgba(239, 68, 68, 0.1);
  color: #dc2626;
}
</style>
