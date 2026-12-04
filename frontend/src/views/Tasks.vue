<template>
  <div>
    <div class="panel">
      <h3>创建 Agent 任务</h3>
      <el-form :inline="true" :model="form" label-width="90px">
        <el-form-item label="仓库">
          <el-select v-model="form.repository_id" placeholder="选择仓库" style="width: 260px">
            <el-option v-for="r in store.repositories" :key="r.id" :label="r.name" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="目标">
          <el-input v-model="form.goal" placeholder="自然语言任务需求" style="width: 380px" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="submitting" @click="submit">运行</el-button>
        </el-form-item>
      </el-form>
    </div>

    <div class="panel" style="margin-top: 18px">
      <div class="section-head">
        <h3>任务列表</h3>
        <el-tag v-if="liveTaskId" type="success" size="small" effect="dark">
          实时跟踪 {{ liveTaskId.slice(0, 8) }}
        </el-tag>
      </div>
      <el-table :data="store.tasks" size="small" empty-text="暂无任务" @row-click="selectTask" highlight-current-row>
        <el-table-column prop="id" label="ID" width="120" />
        <el-table-column prop="user_goal" label="目标" />
        <el-table-column prop="status" label="状态" width="180">
          <template #default="{ row }">
            <el-tag :type="statusTag(row.status)" size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="step_count" label="步数" width="70" />
      </el-table>
    </div>

    <!-- Real-time execution trace via SSE -->
    <div v-if="liveTaskId || events.length" class="panel" style="margin-top: 18px">
      <div class="section-head">
        <h3>Agent 执行轨迹 <span class="sub">（SSE 实时）</span></h3>
        <div>
          <el-tag size="small" type="info">{{ events.length }} 事件</el-tag>
          <el-button link size="small" style="margin-left:10px" @click="clearTrace">清空</el-button>
        </div>
      </div>
      <div class="trace">
        <div v-for="ev in events" :key="ev.event_id" class="trace-row" :class="ev.status">
          <span class="seq">#{{ ev.sequence }}</span>
          <span class="badge">{{ ev.event_type }}</span>
          <span v-if="ev.node" class="node">{{ ev.node }}</span>
          <span v-if="ev.tool" class="tool">工具: {{ ev.tool }}</span>
          <span v-if="ev.duration_ms" class="dur">{{ ev.duration_ms }}ms</span>
          <span class="time">{{ formatTime(ev.timestamp) }}</span>
        </div>
        <div v-if="!events.length" class="empty">等待事件流…（创建任务后将实时显示节点与工具调用）</div>
      </div>
    </div>

    <div v-if="report" class="panel" style="margin-top: 18px">
      <h3>执行报告 · {{ report.task_id }}</h3>
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="状态">{{ report.status }}</el-descriptions-item>
        <el-descriptions-item label="模式">{{ report.mode }}</el-descriptions-item>
        <el-descriptions-item label="步数">{{ report.final_report?.steps }}</el-descriptions-item>
        <el-descriptions-item label="验证通过">{{ report.final_report?.verification_passed }}</el-descriptions-item>
      </el-descriptions>
      <h4>候选缺陷位置</h4>
      <el-table :data="report.final_report?.candidate_locations || []" size="small" empty-text="无">
        <el-table-column prop="file_path" label="文件" />
        <el-table-column prop="defect_type" label="类型" />
        <el-table-column prop="score" label="评分" />
      </el-table>
      <h4>补丁审查</h4>
      <el-table :data="patches" size="small" empty-text="无补丁">
        <el-table-column prop="patch_hash" label="哈希" width="120" />
        <el-table-column prop="status" label="状态" width="100" />
        <el-table-column prop="verified" label="已验证" width="90" />
        <el-table-column label="操作" width="160">
          <template #default="{ row }">
            <el-button link type="success" @click="decide(row.id, 'accept')">接受</el-button>
            <el-button link type="danger" @click="decide(row.id, 'reject')">拒绝</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div v-if="liveTaskId" style="margin-top:10px">
        <el-button size="small" type="danger" plain :disabled="terminal" @click="cancel">取消任务</el-button>
      </div>
      <pre v-if="report.final_report?.limitations?.length" class="limits">{{ report.final_report.limitations.join('\n') }}</pre>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref, onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { api, subscribeTaskEvents, isTerminalEvent } from '@/api'
import { useAppStore } from '@/stores'
import type { FinalReport, Patch, AgentEvent } from '@/types'

const store = useAppStore()
const route = useRoute()
const form = reactive({ repository_id: '', goal: '', commit: '' })
const submitting = ref(false)
const report = ref<{ task_id: string; status: string; mode: string; final_report: FinalReport | null } | null>(null)
const patches = ref<Patch[]>([])
const events = ref<AgentEvent[]>([])
const liveTaskId = ref<string | null>(null)
const terminal = ref(false)
let dispose: (() => void) | null = null

onMounted(() => {
  const rid = route.query.repository_id as string
  if (rid) form.repository_id = rid
})
onUnmounted(() => { if (dispose) dispose() })

function statusTag(status: string) {
  if (['completed'].includes(status)) return 'success'
  if (['failed', 'cancelled', 'budget_exceeded', 'interrupted'].includes(status)) return 'danger'
  if (['running', 'queued', 'waiting_approval'].includes(status)) return 'warning'
  return 'info'
}

function formatTime(ts: string) {
  const d = new Date(ts)
  return isNaN(d.getTime()) ? ts : d.toLocaleTimeString('zh-CN', { hour12: false })
}

function clearTrace() { events.value = [] }

async function attachStream(taskId: string) {
  if (dispose) dispose()
  liveTaskId.value = taskId
  terminal.value = false
  events.value = []
  dispose = subscribeTaskEvents(
    taskId,
    (ev) => {
      // De-dup by sequence (native reconnect may replay a bounded tail).
      if (events.value.some(e => e.sequence === ev.sequence)) return
      events.value.push(ev)
      if (isTerminalEvent(ev.event_type)) terminal.value = true
    },
    () => { /* EventSource auto-reconnects with Last-Event-ID */ },
  )
}

async function submit() {
  submitting.value = true
  try {
    // POST now returns immediately (status=created); attach the SSE stream
    // before the background Agent emits its first event.
    const task = await api.createTask({ repository_id: form.repository_id, goal: form.goal })
    await attachStream(task.id)
    await store.refreshTasks()
  } finally { submitting.value = false }
}

async function selectTask(row: { id: string }) {
  await attachStream(row.id)
  await refreshResult(row.id)
}

async function refreshResult(taskId: string) {
  report.value = await api.taskReport(taskId)
  patches.value = await api.taskPatches(taskId)
}

async function decide(id: string, decision: string) {
  await api.approvePatch(id, decision)
  if (report.value) await refreshResult(report.value.task_id)
}

async function cancel() {
  if (!liveTaskId.value) return
  await api.cancelTask(liveTaskId.value)
  await store.refreshTasks()
}
</script>

<style scoped>
.section-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.section-head h3 { margin: 0; }
.sub { font-size: 12px; color: #86909c; font-weight: normal; }
.trace { max-height: 340px; overflow-y: auto; border: 1px solid var(--border); border-radius: 4px; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 12px; }
.trace-row { display: flex; gap: 10px; align-items: center; padding: 5px 10px; border-bottom: 1px solid #f2f3f5; }
.trace-row.ok { border-left: 3px solid #00b42a; }
.trace-row.error, .trace-row.failed { border-left: 3px solid #f53f3f; }
.trace-row.pending { border-left: 3px solid #ff7d00; }
.seq { color: #c9cdd4; width: 46px; }
.badge { color: #4a7cf7; min-width: 150px; }
.node { color: #1f2329; }
.tool { color: #722ed1; }
.dur { color: #86909c; }
.time { margin-left: auto; color: #c9cdd4; }
.empty { padding: 18px; color: #86909c; text-align: center; }
.limits { white-space: pre-wrap; color: #86909c; font-size: 12px; background: #f7f8fa; padding: 10px; border-radius: 4px; }
</style>
