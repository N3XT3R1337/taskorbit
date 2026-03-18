import axios from 'axios'
import type {
  SystemStats,
  WorkerInfo,
  TaskInfo,
  QueueInfo,
  TimelineEvent,
  FailureRecord,
  TaskFilters,
  PaginatedResponse
} from '@/types'

const api = axios.create({
  baseURL: '/api',
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json'
  }
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const message = error.response?.data?.detail || error.message || 'An error occurred'
    console.error('API Error:', message)
    return Promise.reject(error)
  }
)

export async function getSystemStats(): Promise<SystemStats> {
  const { data } = await api.get<SystemStats>('/stats')
  return data
}

export async function getWorkers(): Promise<WorkerInfo[]> {
  const { data } = await api.get<WorkerInfo[]>('/workers')
  return data
}

export async function getWorkerById(id: string): Promise<WorkerInfo> {
  const { data } = await api.get<WorkerInfo>(`/workers/${id}`)
  return data
}

export async function getTasks(filters?: TaskFilters): Promise<PaginatedResponse<TaskInfo>> {
  const { data } = await api.get<PaginatedResponse<TaskInfo>>('/tasks', { params: filters })
  return data
}

export async function getTaskById(id: string): Promise<TaskInfo> {
  const { data } = await api.get<TaskInfo>(`/tasks/${id}`)
  return data
}

export async function getQueues(): Promise<QueueInfo[]> {
  const { data } = await api.get<QueueInfo[]>('/queues')
  return data
}

export async function getTimeline(from: string, to: string): Promise<TimelineEvent[]> {
  const { data } = await api.get<TimelineEvent[]>('/timeline', { params: { from, to } })
  return data
}

export async function getFailureStats(): Promise<FailureRecord[]> {
  const { data } = await api.get<FailureRecord[]>('/failures')
  return data
}

export async function retryTask(id: string): Promise<void> {
  await api.post(`/tasks/${id}/retry`)
}

export async function revokeTask(id: string): Promise<void> {
  await api.post(`/tasks/${id}/revoke`)
}

export async function purgeQueue(name: string): Promise<void> {
  await api.post(`/queues/${name}/purge`)
}

export async function scaleWorker(id: string, concurrency: number): Promise<void> {
  await api.post(`/workers/${id}/scale`, { concurrency })
}

export default api
