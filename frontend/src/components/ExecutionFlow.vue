<script setup lang="ts">
import {computed,ref} from 'vue'
import type {AgentEvent} from '@/types'
import {observedVisits} from '@/utils/execution'
const props=defineProps<{events:AgentEvent[]}>()
const selected=ref('')
const visits=computed(()=>observedVisits(props.events))
const detail=computed(()=>visits.value.find(e=>e.event_id===selected.value))
const labels:Record<string,string>={initialize_task:'初始化',inspect_repository:'仓库检查',understand_goal:'理解目标',plan_task:'制定计划',select_action:'选择行动',retrieve_context:'检索上下文',execute_tool:'执行工具',observe_result:'观察结果',localize_fault:'缺陷定位',generate_test:'生成测试',generate_patch:'生成补丁',verify_patch:'验证补丁',recover_from_failure:'失败恢复',replan_task:'重新规划',human_review:'人工审查',finalize_task:'任务收尾'}
</script>
<template><section class="flow-section"><div class="section-title"><h2>执行路径</h2><p class="subtitle">按真实 node_completed 事件排列；重复节点代表再次访问，不是预设工作流。</p></div><div v-if="visits.length" class="flow-canvas"><template v-for="(v,i) in visits" :key="v.event_id"><span v-if="i" class="flow-connector" aria-hidden="true">→</span><button class="flow-node" :class="{chosen:selected===v.event_id}" :aria-pressed="selected===v.event_id" @click="selected=v.event_id"><small class="mono">#{{v.sequence}}</small><strong>{{labels[v.node]||v.node}}</strong><span class="mono">{{v.node}}</span></button></template></div><p v-else class="empty">尚未收到已完成节点。运行任务后显示实际路径。</p><div v-if="detail" class="flow-detail"><div class="row spread"><strong>{{detail.node}}</strong><span class="muted mono">#{{detail.sequence}}</span></div><pre class="codebox">{{JSON.stringify(detail.payload,null,2)}}</pre></div></section></template>
