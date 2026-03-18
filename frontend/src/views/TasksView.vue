<template>
  <div class="tasks-view">
    <div class="filter-bar">
      <div class="filter-group">
        <select v-model="statusFilter" @change="applyFilters" class="filter-select">
          <option value="">All Statuses</option>
          <option v-for="s in statusOptions" :key="s" :value="s">{{ s }}</option>
        </select>
        <select v-model="queueFilter" @change="applyFilters" class="filter-select">
          <option value="">All Queues</option>
          <option v-for="q in availableQueues" :key="q" :value="q">{{ q }}</option>
        </select>
        <div class="search-input-wrapper">
          <span class="search-icon">\u2315</span>
          <input
            v-model="searchQuery"
            @input="debounceSearch"
            type="text"
            placeholder="Search by name or ID..."
            class="search-input"
          />
        </div>
      </div>
      <div class="filter-actions">
        <button class="btn-clear" @click="clearFilters">Clear Filters</button>
        <span class="result-count">{{ store.pagination.total }} tasks</span>
      </div>
    </div>

    <div v-if="store.loading" class="loading-state">Loading tasks...</div>

    <TaskTable
      v-else
      :tasks="store.tasks"
      @select="goToTask"
      @sort="handleSort"
    />

    <div class="pagination" v-if="store.pagination.pages > 1">
      <button
        class="page-btn"
        :disabled="store.pagination.page <= 1"
        @click="goToPage(store.pagination.page - 1)"
      >
        \u2190 Prev
      </button>
      <div class="page-numbers">
        <button
          v-for="p in visiblePages"
          :key="p"
          class="page-btn"
          :class="{ active: p === store.pagination.page }"
          @click="goToPage(p)"
        >
          {{ p }}
        </button>
      </div>
      <button
        class="page-btn"
        :disabled="store.pagination.page >= store.pagination.pages"
        @click="goToPage(store.pagination.page + 1)"
      >
        Next \u2192
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useTasksStore } from '@/stores/tasks'
import { TaskStatus } from '@/types'
import { getQueues } from '@/api/client'
import TaskTable from '@/components/TaskTable.vue'

const store = useTasksStore()
const router = useRouter()

const statusFilter = ref('')
const queueFilter = ref('')
const searchQuery = ref('')
const availableQueues = ref<string[]>([])
let searchTimeout: ReturnType<typeof setTimeout> | null = null

const statusOptions = Object.values(TaskStatus)

const visiblePages = computed(() => {
  const pages: number[] = []
  const total = store.pagination.pages
  const current = store.pagination.page
  const start = Math.max(1, current - 2)
  const end = Math.min(total, current + 2)
  for (let i = start; i <= end; i++) {
    pages.push(i)
  }
  return pages
})

function applyFilters() {
  store.setFilters({
    status: statusFilter.value as TaskStatus | '',
    queue: queueFilter.value,
    search: searchQuery.value
  })
}

function debounceSearch() {
  if (searchTimeout) clearTimeout(searchTimeout)
  searchTimeout = setTimeout(applyFilters, 300)
}

function clearFilters() {
  statusFilter.value = ''
  queueFilter.value = ''
  searchQuery.value = ''
  store.setFilters({ status: '', queue: '', search: '', page: 1 })
}

function handleSort(field: string, order: 'asc' | 'desc') {
  store.setFilters({ sort_by: field, sort_order: order })
}

function goToPage(page: number) {
  store.filters.page = page
  store.fetchTasks()
}

function goToTask(id: string) {
  router.push(`/tasks/${id}`)
}

onMounted(async () => {
  store.fetchTasks()
  try {
    const queues = await getQueues()
    availableQueues.value = queues.map(q => q.name)
  } catch {
    availableQueues.value = []
  }
})
</script>

<style scoped>
.tasks-view {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.filter-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}

.filter-group {
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
}

.filter-select {
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 8px;
  padding: 8px 12px;
  color: var(--text-primary);
  font-size: 13px;
  cursor: pointer;
  min-width: 150px;
  appearance: none;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'%3E%3Cpath fill='%2394a3b8' d='M6 8L1 3h10z'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 12px center;
  padding-right: 32px;
}

.filter-select option {
  background: var(--bg-secondary);
  color: var(--text-primary);
}

.search-input-wrapper {
  position: relative;
  display: flex;
  align-items: center;
}

.search-icon {
  position: absolute;
  left: 12px;
  color: var(--text-secondary);
  font-size: 14px;
}

.search-input {
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 8px;
  padding: 8px 12px 8px 32px;
  color: var(--text-primary);
  font-size: 13px;
  width: 260px;
  outline: none;
  transition: border-color 0.15s;
}

.search-input::placeholder {
  color: var(--text-secondary);
}

.search-input:focus {
  border-color: var(--accent-color);
}

.filter-actions {
  display: flex;
  align-items: center;
  gap: 16px;
}

.btn-clear {
  padding: 8px 14px;
  border: 1px solid var(--border-color);
  border-radius: 8px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
}

.btn-clear:hover {
  color: var(--text-primary);
  border-color: var(--text-secondary);
}

.result-count {
  font-size: 13px;
  color: var(--text-secondary);
  white-space: nowrap;
}

.loading-state {
  text-align: center;
  color: var(--text-secondary);
  padding: 60px;
  font-size: 14px;
}

.pagination {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 8px;
  padding-top: 8px;
}

.page-numbers {
  display: flex;
  gap: 4px;
}

.page-btn {
  padding: 6px 12px;
  border: 1px solid var(--border-color);
  border-radius: 6px;
  background: var(--card-bg);
  color: var(--text-secondary);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s;
}

.page-btn:hover:not(:disabled) {
  background: var(--bg-tertiary);
  color: var(--text-primary);
}

.page-btn.active {
  background: var(--accent-color);
  color: white;
  border-color: var(--accent-color);
}

.page-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
</style>
