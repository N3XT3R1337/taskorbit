import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { SystemStats, WorkerInfo, QueueInfo, TaskInfo } from '@/types'
import { getSystemStats, getWorkers, getQueues, getTasks } from '@/api/client'

export const useDashboardStore = defineStore('dashboard', () => {
  const stats = ref<SystemStats | null>(null)
  const workers = ref<WorkerInfo[]>([])
  const queues = ref<QueueInfo[]>([])
  const recentTasks = ref<TaskInfo[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  const pollingInterval = ref<ReturnType<typeof setInterval> | null>(null)

  async function fetchAll() {
    loading.value = true
    error.value = null
    try {
      const [statsData, workersData, queuesData, tasksData] = await Promise.all([
        getSystemStats(),
        getWorkers(),
        getQueues(),
        getTasks({ per_page: 10, sort_by: 'created_at', sort_order: 'desc' })
      ])
      stats.value = statsData
      workers.value = workersData
      queues.value = queuesData
      recentTasks.value = tasksData.items
    } catch (e: any) {
      error.value = e.message || 'Failed to fetch dashboard data'
    } finally {
      loading.value = false
    }
  }

  function startPolling() {
    stopPolling()
    fetchAll()
    pollingInterval.value = setInterval(fetchAll, 3000)
  }

  function stopPolling() {
    if (pollingInterval.value) {
      clearInterval(pollingInterval.value)
      pollingInterval.value = null
    }
  }

  return {
    stats,
    workers,
    queues,
    recentTasks,
    loading,
    error,
    fetchAll,
    startPolling,
    stopPolling
  }
})
