import type { Health, Repository, Task, Patch, FinalReport, AgentEvent, CodeFile, SourceFile, TestRun, RuntimeSettings, BenchmarkRun, ReviewMemory, BenchmarkCatalog } from '@/types'

const BASE = '/api/v1'

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const resp = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!resp.ok) {
    const detail = await resp.text()
    throw new Error(`API ${resp.status}: ${detail}`)
  }
  return resp.json() as Promise<T>
}

export const api = {
  health: () => request<Health>('/health'),
  listRepositories: () => request<Repository[]>('/repositories'),
  importRepository: (data: { name: string; source_type: string; source_uri: string; commit?: string }) =>
    request<Repository>('/repositories', { method: 'POST', body: JSON.stringify(data) }),
  repoTree: (id: string) => request<{ repository_id: string; files: CodeFile[] }>(`/repositories/${id}/tree`),
  importDemo: () => request<Repository>('/repositories/demo', {method:'POST'}),
  repoFile: (id:string,path:string) => request<SourceFile>(`/repositories/${id}/file?path=${encodeURIComponent(path)}`),
  repoSummary: (id:string) => request<Record<string,unknown>>(`/repositories/${id}/summary`),
  taskTests: (id:string) => request<TestRun[]>(`/tasks/${id}/tests`),
  settings: () => request<RuntimeSettings>('/settings/runtime'),
  reviewMemory: (id:string) => request<ReviewMemory[]>(`/repositories/${id}/memory`),
  benchmarkCatalog: () => request<BenchmarkCatalog>('/benchmarks/catalog'),
  benchmarkRuns: () => request<BenchmarkRun[]>('/benchmarks/runs'),
  listTasks: () => request<Task[]>('/tasks'),
  createTask: (data: { repository_id: string; goal: string; commit?: string }) =>
    request<Task>('/tasks', { method: 'POST', body: JSON.stringify(data) }),
  taskReport: (id: string) =>
    request<{ task_id: string; status: string; mode: string; final_report: FinalReport | null }>(`/tasks/${id}/report`),
  taskPatches: (id: string) => request<Patch[]>(`/tasks/${id}/patches`),
  approvePatch: (id: string, decision: string) =>
    request<{ patch_id: string; decision: string }>(`/patches/${id}/approve?decision=${decision}`, { method: 'POST' }),
  cancelTask: (id: string) =>
    request<{ task_id: string; cancel_requested: boolean }>(`/tasks/${id}/cancel`, { method: 'POST' }),
  resumeTask: (id: string) => request<{task_id:string;resume_requested:boolean}>(`/tasks/${id}/resume`, {method:"POST"}),
  taskRuntime: (id: string) => request<Record<string, unknown>>(`/tasks/${id}/runtime`),
  /** Fetch historical events after a cursor (for gap-free reconnect). */
  eventHistory: (id: string, after: number = 0) =>
    request<AgentEvent[]>(`/tasks/${id}/events/history?last_event_id=${after}`),
}

/**
 * Subscribe to a task's real-time SSE event stream.
 * Native EventSource auto-reconnects and sends Last-Event-ID; the backend
 * replays events after that cursor, so no events are lost across reconnects.
 * Returns a disposer that closes the stream.
 */
export function subscribeTaskEvents(
  taskId: string,
  onEvent: (event: AgentEvent) => void,
  onError?: (err: Event) => void,
  onOpen?: () => void,
  afterSequence = 0,
): () => void {
  const url = `${BASE}/tasks/${encodeURIComponent(taskId)}/events?last_event_id=${afterSequence}`
  const source = new EventSource(url)
  source.onopen = () => onOpen?.()
  source.onmessage = (msg) => {
    try {
      onEvent(JSON.parse(msg.data) as AgentEvent)
    } catch {
      // Ignore malformed frames / heartbeat comments.
    }
  }
  source.onerror = (err) => {
    if (onError) onError(err)
  }
  return () => source.close()
}

export function isTerminalEvent(eventType: string): boolean {
  return ['task_completed', 'task_failed', 'task_cancelled', 'task_budget_exceeded', 'approval_required', 'task_interrupted'].includes(eventType)
}
