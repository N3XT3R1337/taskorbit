import { defineStore } from 'pinia'
import { ref, reactive } from 'vue'
import type { TaskInfo, TaskFilters, PaginatedResponse } from '@/types'
import { getTasks, getTaskById, retryTask as apiRetryTask, revokeTask as apiRevokeTask } from '@/api/client'

export const useTasksStore = defineStore('tasks', () => {
  const tasks = ref<TaskInfo[]>([])
  const currentTask = ref<TaskInfo | null>(null)
  const filters = reactive<TaskFilters>({
    status: '',
    queue: '',
    search: '',
    page: 1,
    per_page: 20,
    sort_by: 'created_at',
    sort_order: 'desc'
  })
  const pagination = reactive({
    total: 0,
    page: 1,
    per_page: 20,
    pages: 0
  })
  const loading = ref(false)

  async function fetchTasks() {
    loading.value = true
    try {
      const cleanFilters: TaskFilters = { ...filters }
      if (!cleanFilters.status) delete cleanFilters.status
      if (!cleanFilters.queue) delete cleanFilters.queue
      if (!cleanFilters.search) delete cleanFilters.search
      const data: PaginatedResponse<TaskInfo> = await getTasks(cleanFilters)
      tasks.value = data.items
      pagination.total = data.total
      pagination.page = data.page
      pagination.per_page = data.per_page
      pagination.pages = data.pages
    } catch {
      tasks.value = []
    } finally {
      loading.value = false
    }
  }

  async function fetchTask(id: string) {
    loading.value = true
    try {
      currentTask.value = await getTaskById(id)
    } catch {
      currentTask.value = null
    } finally {
      loading.value = false
    }
  }

  async function retryTask(id: string) {
    await apiRetryTask(id)
    if (currentTask.value?.id === id) {
      await fetchTask(id)
    }
    await fetchTasks()
  }

  async function revokeTask(id: string) {
    await apiRevokeTask(id)
    if (currentTask.value?.id === id) {
      await fetchTask(id)
    }
    await fetchTasks()
  }

  function setFilters(newFilters: Partial<TaskFilters>) {
    Object.assign(filters, newFilters)
    filters.page = 1
    fetchTasks()
  }

  return {
    tasks,
    currentTask,
    filters,
    pagination,
    loading,
    fetchTasks,
    fetchTask,
    retryTask,
    revokeTask,
    setFilters
  }
})
