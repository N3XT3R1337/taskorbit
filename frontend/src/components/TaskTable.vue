<template>
  <div class="task-table-wrapper">
    <table class="task-table">
      <thead>
        <tr>
          <th @click="sort('id')" class="sortable">
            ID <span v-if="sortBy === 'id'">{{ sortIcon }}</span>
          </th>
          <th @click="sort('name')" class="sortable">
            Name <span v-if="sortBy === 'name'">{{ sortIcon }}</span>
          </th>
          <th>Status</th>
          <th @click="sort('queue')" class="sortable">
            Queue <span v-if="sortBy === 'queue'">{{ sortIcon }}</span>
          </th>
          <th>Priority</th>
          <th>Worker</th>
          <th @click="sort('created_at')" class="sortable">
            Created <span v-if="sortBy === 'created_at'">{{ sortIcon }}</span>
          </th>
          <th>Runtime</th>
          <th>Retries</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="task in tasks"
          :key="task.id"
          @click="$emit('select', task.id)"
          class="task-row"
        >
          <td class="task-id" :title="task.id">{{ task.id.slice(0, 8) }}</td>
          <td class="task-name">{{ task.name }}</td>
          <td><StatusBadge :status="task.status" /></td>
          <td>{{ task.queue }}</td>
          <td>{{ task.priority }}</td>
          <td class="worker-cell">{{ task.worker_id ? task.worker_id.slice(0, 8) : '\u2014' }}</td>
          <td>{{ formatDate(task.created_at) }}</td>
          <td>{{ task.runtime !== null ? task.runtime.toFixed(2) + 's' : '\u2014' }}</td>
          <td>{{ task.retries }}/{{ task.max_retries }}</td>
        </tr>
        <tr v-if="tasks.length === 0">
          <td colspan="9" class="empty-row">No tasks found</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import type { TaskInfo } from '@/types'
import StatusBadge from './StatusBadge.vue'

defineProps<{
  tasks: TaskInfo[]
}>()

const emit = defineEmits<{
  select: [id: string]
  sort: [field: string, order: 'asc' | 'desc']
}>()

const sortBy = ref('created_at')
const sortOrder = ref<'asc' | 'desc'>('desc')

const sortIcon = computed(() => sortOrder.value === 'asc' ? '\u25B2' : '\u25BC')

function sort(field: string) {
  if (sortBy.value === field) {
    sortOrder.value = sortOrder.value === 'asc' ? 'desc' : 'asc'
  } else {
    sortBy.value = field
    sortOrder.value = 'desc'
  }
  emit('sort', sortBy.value, sortOrder.value)
}

function formatDate(iso: string): string {
  const d = new Date(iso)
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit'
  })
}
</script>

<style scoped>
.task-table-wrapper {
  overflow-x: auto;
  border-radius: 12px;
  border: 1px solid var(--border-color);
}

.task-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.task-table thead {
  background: var(--bg-tertiary);
}

.task-table th {
  padding: 12px 16px;
  text-align: left;
  font-weight: 600;
  color: var(--text-secondary);
  text-transform: uppercase;
  font-size: 11px;
  letter-spacing: 0.5px;
  white-space: nowrap;
  border-bottom: 1px solid var(--border-color);
}

.task-table th.sortable {
  cursor: pointer;
  user-select: none;
}

.task-table th.sortable:hover {
  color: var(--text-primary);
}

.task-table td {
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-color);
  color: var(--text-primary);
}

.task-row {
  cursor: pointer;
  transition: background 0.15s;
}

.task-row:hover {
  background: var(--bg-tertiary);
}

.task-id {
  font-family: 'Courier New', monospace;
  color: var(--accent-color);
  font-size: 12px;
}

.task-name {
  font-weight: 500;
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.worker-cell {
  font-family: 'Courier New', monospace;
  font-size: 12px;
  color: var(--text-secondary);
}

.empty-row {
  text-align: center;
  color: var(--text-secondary);
  padding: 40px 16px;
}
</style>
