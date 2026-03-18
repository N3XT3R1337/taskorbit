export enum TaskStatus {
  PENDING = 'PENDING',
  RECEIVED = 'RECEIVED',
  STARTED = 'STARTED',
  SUCCESS = 'SUCCESS',
  FAILURE = 'FAILURE',
  REVOKED = 'REVOKED',
  RETRY = 'RETRY',
  REJECTED = 'REJECTED'
}

export interface WorkerInfo {
  id: string
  hostname: string
  pid: number
  status: string
  active_tasks: number
  completed_tasks: number
  failed_tasks: number
  uptime: number
  last_heartbeat: string
  concurrency: number
  cpu_usage: number
  memory_usage: number
  queues: string[]
}

export interface TaskInfo {
  id: string
  name: string
  status: TaskStatus
  args: any[]
  kwargs: Record<string, any>
  queue: string
  priority: number
  worker_id: string | null
  created_at: string
  started_at: string | null
  completed_at: string | null
  runtime: number | null
  retries: number
  max_retries: number
  result: any
  exception: string | null
  traceback: string | null
  eta: string | null
  rate_limit: string | null
}

export interface QueueInfo {
  name: string
  depth: number
  consumers: number
  rate_in: number
  rate_out: number
}

export interface SystemStats {
  total_tasks: number
  active_tasks: number
  completed_tasks: number
  failed_tasks: number
  avg_runtime: number
  tasks_per_second: number
  active_workers: number
  total_workers: number
  queue_depths: Record<string, number>
}

export interface TimelineEvent {
  task_id: string
  task_name: string
  worker_id: string
  start_time: string
  end_time: string | null
  status: TaskStatus
  queue: string
}

export interface FailureRecord {
  task_name: string
  count: number
  last_failure: string
  error_type: string
}

export interface TaskFilters {
  status?: TaskStatus | ''
  queue?: string
  search?: string
  page?: number
  per_page?: number
  sort_by?: string
  sort_order?: 'asc' | 'desc'
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  per_page: number
  pages: number
}
