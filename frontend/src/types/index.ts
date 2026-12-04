export interface Health {
  status: string
  version: string
  mode: 'mock' | 'real'
  docker_available: boolean
  database_ok: boolean
}

export interface Repository {
  id: string
  name: string
  source_type: string
  source_uri: string
  default_commit: string | null
  indexed: boolean
  created_at: string
}

export interface Task {
  id: string
  repository_id: string
  thread_id: string
  status: string
  mode: string
  current_step: string | null
  step_count: number
  user_goal: string
  created_at: string
}

export interface Patch {
  id: string
  base_commit: string
  patch_hash: string
  status: string
  verified: boolean
  unified_diff: string
  created_at: string
}

export interface FinalReport {
  task_id: string
  goal: string
  candidate_locations: Array<Record<string, unknown>>
  patch_attempts: number
  verification_passed: boolean
  approval: string
  steps: number
  mode: string
  limitations: string[]
}

/** Real-time Agent execution event delivered over SSE. */
export interface AgentEvent {
  event_id: string
  sequence: number
  task_id: string
  timestamp: string
  event_type: string
  node: string
  tool: string
  status: string
  duration_ms: number
  payload: Record<string, unknown>
}
