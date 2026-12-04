export interface Health {
  status: string
  version: string
  mode: 'mock' | 'real'
  provider_mode?: string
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
  rationale?: string | null
  created_at: string
}

export interface FinalReport {
  task_id: string
  goal: string
  candidate_locations: Array<Record<string, unknown>>
  patch_source?: string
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
export interface CodeFile { path:string; is_test:boolean; loc:number; symbols:{name:string;kind:string;line:number}[] }
export interface SourceFile { path:string; content:string; line_count:number }
export interface TestRun { id:string; phase:string; exit_code:number|null; collected:number; passed:number; failed:number; skipped:number; duration_ms:number|null; cases:{nodeid:string;outcome:string;message:string|null;traceback_text:string|null}[] }
export interface RuntimeSettings { provider_mode:string; provider:string; model:string; configured:boolean; timeout_seconds:number; retrieval_top_k:number; embedding_model:string; embedding_enabled:boolean; max_agent_steps:number; max_tool_calls:number; max_patch_attempts:number; task_timeout_seconds:number; token_budget:number|null; checkpoint_persistent:boolean }
export interface BenchmarkRun { id:string; mode:string; metrics:Record<string,{tasks:number;repair_success_rate:number;top1_accuracy:number;mrr:number;avg_tool_calls:number}> }

export interface ReviewMemory { id:string; category:string; strategy:string; verified:boolean; conditions:{base_commit:string; patch_hash:string; mode:string; validation_scope:string} }
export interface BenchmarkCatalog {mode:string; methods:string[]; datasets:{split:string;count:number;tasks:{task_id:string;bug_type:string;difficulty:string}[]}[];real_model_enabled:boolean;execution:string}
