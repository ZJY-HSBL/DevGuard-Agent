<script setup lang="ts">
import {ref,watch,onMounted,computed} from 'vue'
import {useRoute} from 'vue-router'
import {useAppStore} from '@/stores'
import {api} from '@/api'
import type {TestRun} from '@/types'
import TaskPicker from '@/components/TaskPicker.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import EmptyState from '@/components/EmptyState.vue'
const store=useAppStore(),route=useRoute(),id=ref(''),runs=ref<TestRun[]>([]),error=ref(''),loading=ref(false),filter=ref('all');let gen=0
async function load(){const g=++gen;runs.value=[];error.value='';if(!id.value)return;loading.value=true;try{const r=await api.taskTests(id.value);if(g===gen)runs.value=r}catch(e){if(g===gen)error.value=String(e)}finally{if(g===gen)loading.value=false}}
watch(id,load);onMounted(async()=>{await store.refreshTasks();id.value=typeof route.query.task_id==='string'?route.query.task_id:store.tasks[0]?.id||''})
const totals=computed(()=>runs.value.reduce((a,r)=>({passed:a.passed+r.passed,failed:a.failed+r.failed,skipped:a.skipped+r.skipped,collected:a.collected+r.collected}),{passed:0,failed:0,skipped:0,collected:0}))
</script>
<template><div><div class="page-head"><div><div class="eyebrow">TEST OBSERVABILITY</div><h1>测试中心</h1><p class="subtitle">查看实际持久化的测试执行记录与失败堆栈。</p></div><button class="btn" @click="load" :disabled="!id||loading">刷新</button></div><section class="panel panel-body"><TaskPicker v-model="id"/></section><div v-if="error" class="notice error section-gap">{{error}}</div><div v-if="runs.length" class="metric-grid section-gap"><div v-for="(v,k) in totals" :key="k" class="panel metric"><span class="muted">{{k}}</span><div class="metric-value">{{v}}</div><small>已保存测试运行合计</small></div></div><div v-if="loading" class="loading">加载测试结果…</div><section v-else class="panel section-gap"><div class="panel-head"><h2>执行明细</h2><select class="search-input" style="width:135px" v-model="filter" aria-label="筛选测试"><option value="all">全部</option><option value="failed">失败</option><option value="passed">通过</option><option value="skipped">跳过</option></select></div><div class="panel-body stack" v-if="runs.length"><section v-for="r in runs" :key="r.id" class="panel"><div class="panel-head"><span class="mono">{{r.phase}} · {{r.id.slice(0,8)}}</span><StatusBadge :value="r.collected===0||r.exit_code===null?'unverified':r.exit_code===0?'passed':'failed'"/></div><div class="panel-body"><div class="row wrap muted">{{r.collected}} collected · {{r.passed}} passed · {{r.failed}} failed · {{r.skipped}} skipped · {{r.duration_ms??'—'}} ms</div><details v-for="c in r.cases.filter(c=>filter==='all'||c.outcome===filter)" :key="c.nodeid" class="section-gap"><summary><StatusBadge :value="c.outcome"/> <span class="mono">{{c.nodeid}}</span></summary><pre v-if="c.message||c.traceback_text" class="codebox">{{c.traceback_text||c.message}}</pre></details></div></section></div><EmptyState v-else title="没有测试记录" detail="空记录不代表测试通过；需要可用的隔离执行环境。"/></section></div></template>
