<script setup lang="ts">
import {ref,onMounted} from 'vue'
import {api} from '@/api'
import type {BenchmarkRun} from '@/types'
import EmptyState from '@/components/EmptyState.vue'
const runs=ref<BenchmarkRun[]>([]),error=ref(''),loading=ref(false)
async function load(){loading.value=true;error.value='';try{runs.value=await api.benchmarkRuns()}catch(e){error.value=String(e)}finally{loading.value=false}}
onMounted(load)
</script>
<template><div><div class="page-head"><div><div class="eyebrow">EVALUATION LAB</div><h1>算法评测</h1><p class="subtitle">对照方法、独立验证及消融实验的统一结果入口。</p></div><button class="btn" @click="load" :disabled="loading">刷新记录</button></div><div class="notice warn">当前仅展示已保存的规则桩（stub）实验记录，用于检查评测流程，不代表真实 LLM 性能。暂不从 Web 启动尚未安全隔离的评测器。</div><div v-if="error" class="notice error">{{error}}</div><div v-if="loading" class="loading">加载评测记录…</div><section v-for="r in runs" :key="r.id" class="panel section-gap"><div class="panel-head"><h2>{{r.id}}</h2><span class="pill warn">{{r.mode}}</span></div><div class="table-wrap"><table class="data-table"><thead><tr><th>方法</th><th>任务数</th><th>修复通过率（stub）</th><th>Top-1</th><th>MRR</th><th>平均工具调用</th></tr></thead><tbody><tr v-for="(m,key) in r.metrics" :key="key"><td class="mono">{{key}}</td><td>{{m.tasks}}</td><td><div class="row"><div class="bar"><span :style="{width:Math.max(0,Math.min(100,m.repair_success_rate*100))+'%'}"></span></div>{{(m.repair_success_rate*100).toFixed(0)}}%</div></td><td>{{(m.top1_accuracy*100).toFixed(0)}}%</td><td>{{m.mrr.toFixed(2)}}</td><td>{{m.avg_tool_calls.toFixed(1)}}</td></tr></tbody></table></div></section><section v-if="!loading&&!runs.length" class="panel"><EmptyState title="暂无评测结果" detail="真实模型接入后再开展对照与消融实验。"/></section></div></template>
