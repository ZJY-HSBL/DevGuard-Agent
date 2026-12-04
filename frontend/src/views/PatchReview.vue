<script setup lang="ts">
import {ref,computed,watch,onMounted} from 'vue'
import {useRoute} from 'vue-router'
import {api} from '@/api'
import {useAppStore} from '@/stores'
import type {Patch} from '@/types'
import TaskPicker from '@/components/TaskPicker.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import EmptyState from '@/components/EmptyState.vue'
import DiffView from '@/components/DiffView.vue'
const store=useAppStore(),route=useRoute(),id=ref(''),patches=ref<Patch[]>([]),selected=ref(''),error=ref(''),busy=ref(false),message=ref('');let gen=0
const patch=computed(()=>patches.value.find(p=>p.id===selected.value)||patches.value[0])
async function load(){const g=++gen;patches.value=[];selected.value='';error.value='';if(!id.value)return;try{const p=await api.taskPatches(id.value);if(g===gen)patches.value=p}catch(e){if(g===gen)error.value=String(e)}}
watch(id,load);onMounted(async()=>{await store.refreshTasks();id.value=typeof route.query.task_id==='string'?route.query.task_id:store.tasks[0]?.id||''})
async function decide(decision:string){if(!patch.value)return;busy.value=true;message.value='';error.value='';try{await api.approvePatch(patch.value.id,decision);message.value='审查决定已记录，任务已继续至终态；未修改原始仓库。';await store.refreshTasks();await load()}catch(e){error.value=String(e)}finally{busy.value=false}}
function download(){if(!patch.value?.unified_diff)return;const url=URL.createObjectURL(new Blob([patch.value.unified_diff],{type:'text/plain'}));const a=document.createElement('a');a.href=url;a.download=patch.value.patch_hash+'.patch';a.click();URL.revokeObjectURL(url)}
</script>
<template><div><div class="page-head"><div><div class="eyebrow">CHANGE CONTROL</div><h1>补丁审查</h1><p class="subtitle">对候选修改进行证据核验与人工审查，不自动写回原始仓库。</p></div></div><div v-if="error" class="notice error">{{error}}</div><div v-if="message" class="notice">{{message}}</div><div class="split"><section class="panel"><div class="panel-head"><h2>Unified Diff</h2><span class="mono muted">{{patch?.patch_hash||'—'}}</span></div><DiffView v-if="patch" :diff="patch.unified_diff"/><EmptyState v-else title="暂无补丁" detail="选择任务查看真实候选补丁。"/></section><section class="panel"><div class="panel-head"><h2>审查详情</h2><StatusBadge :value="patch?.status"/></div><div class="panel-body"><TaskPicker v-model="id"/><div class="field"><label>候选补丁</label><select v-model="selected"><option value="">默认补丁</option><option v-for="p in patches" :key="p.id" :value="p.id">{{p.patch_hash}} · {{p.status}}</option></select></div><template v-if="patch"><div class="kv"><span>基准 Commit</span><b class="mono">{{patch.base_commit.slice(0,12)}}</b></div><div class="kv"><span>验证状态</span><StatusBadge :value="patch.verified"/></div><p v-if="patch.rationale" class="subtitle">{{patch.rationale}}</p><p v-if="!patch.verified" class="notice warn section-gap">当前补丁未通过验证，禁止接受。</p><div class="row wrap section-gap"><button class="btn primary" :disabled="busy||!patch.verified||!patch.unified_diff||['accepted','rejected'].includes(patch.status)" @click="decide('accept')">接受</button><button class="btn danger" :disabled="busy||!patch.verified||['accepted','rejected'].includes(patch.status)" @click="decide('reject')">拒绝</button><button class="btn" :disabled="!patch.unified_diff" @click="download">下载 Diff</button></div></template></div></section></div></div></template>
