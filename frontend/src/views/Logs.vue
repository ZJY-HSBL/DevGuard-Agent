<script setup lang="ts">
import {ref,computed,onMounted,watch,onUnmounted} from 'vue'
import {api,subscribeTaskEvents,isTerminalEvent} from '@/api'
import {useAppStore} from '@/stores'
import type {AgentEvent} from '@/types'
import TaskPicker from '@/components/TaskPicker.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import EmptyState from '@/components/EmptyState.vue'
const store=useAppStore(),id=ref(''),events=ref<AgentEvent[]>([]),query=ref(''),error=ref('');let stop:(()=>void)|undefined,gen=0
function add(e:AgentEvent){if(!events.value.some(x=>x.event_id===e.event_id))events.value=[...events.value,e].sort((a,b)=>a.sequence-b.sequence)}
async function load(){const g=++gen;stop?.();events.value=[];error.value='';if(!id.value)return;try{const r=await api.eventHistory(id.value);if(g!==gen)return;r.forEach(add);const task=store.tasks.find(t=>t.id===id.value);if(!r.some(e=>isTerminalEvent(e.event_type))&&task&&['created','queued','running','cancelling','resuming'].includes(task.status))stop=subscribeTaskEvents(id.value,e=>{if(g!==gen)return;add(e);if(isTerminalEvent(e.event_type))stop?.()})}catch(e){if(g===gen)error.value=String(e)}}
watch(id,load);onMounted(async()=>{await store.refreshTasks();id.value=store.tasks[0]?.id||''});onUnmounted(()=>{gen++;stop?.()})
const visible=computed(()=>events.value.filter(e=>`${e.event_type} ${e.node} ${e.tool} ${e.status}`.toLowerCase().includes(query.value.toLowerCase())))
function download(){const url=URL.createObjectURL(new Blob([JSON.stringify(visible.value,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='task-events.json';a.click();URL.revokeObjectURL(url)}
</script>
<template><div><div class="page-head"><div><div class="eyebrow">EXECUTION AUDIT</div><h1>执行日志</h1><p class="subtitle">按任务查看 SSE 事件、节点、工具及错误摘要。</p></div><button class="btn" :disabled="!visible.length" @click="download">导出 JSON</button></div><div v-if="error" class="notice error">{{error}}</div><section class="panel"><div class="panel-body form-grid"><TaskPicker v-model="id"/><div class="field"><label>搜索日志</label><input v-model="query" placeholder="节点、工具、事件或状态"/></div></div><div v-if="visible.length" class="table-wrap"><table class="data-table"><thead><tr><th>#</th><th>时间</th><th>事件</th><th>节点 / 工具</th><th>状态</th><th>耗时</th></tr></thead><tbody><tr v-for="e in visible" :key="e.event_id"><td>{{e.sequence}}</td><td class="mono">{{new Date(e.timestamp).toLocaleTimeString()}}</td><td><details><summary class="mono">{{e.event_type}}</summary><pre class="codebox">{{JSON.stringify(e.payload,null,2)}}</pre></details></td><td class="mono">{{e.tool||e.node||'—'}}</td><td><StatusBadge :value="e.status"/></td><td>{{e.duration_ms}} ms</td></tr></tbody></table></div><EmptyState v-else title="暂无事件" detail="历史事件目前仅支持当前后端进程中的 SSE 缓存。"/></section></div></template>
