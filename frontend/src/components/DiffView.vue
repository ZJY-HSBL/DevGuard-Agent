<script setup lang="ts">
import { computed,ref } from 'vue'
import {splitDiff} from '@/utils/diff'
const props=defineProps<{diff:string}>(),mode=ref('split')
const lines=computed(()=>props.diff.split('\n')),rows=computed(()=>splitDiff(props.diff))
function kind(s:string){return s.startsWith('+++')||s.startsWith('---')||s.startsWith('@@')||s.startsWith('diff ')?'hunk':s.startsWith('+')?'add':s.startsWith('-')?'del':''}
</script>
<template><div v-if="diff.trim()"><div class="diff-toolbar"><span class="mono muted">{{mode==='split'?'Before / After':'Unified Diff'}}</span><div class="row"><button class="btn small" :class="{primary:mode==='split'}" @click="mode='split'">并排</button><button class="btn small" :class="{primary:mode==='unified'}" @click="mode='unified'">统一</button></div></div><div v-if="mode==='split'" class="splitdiff"><template v-for="(r,i) in rows" :key="i"><span class="diff-line" :class="[r.leftKind,{'missing':!r.left}]"><span class="muted">{{r.leftNo??' '}} </span>{{r.left}}</span><span class="diff-line" :class="[r.rightKind,{'missing':!r.right}]"><span class="muted">{{r.rightNo??' '}} </span>{{r.right}}</span></template></div><div v-else class="diff"><span v-for="(line,i) in lines" :key="i" class="diff-line" :class="kind(line)">{{line || ' '}}</span></div></div><div v-else class="empty"><strong>没有可展示的代码补丁</strong>Mock 模式不会将空 Diff 标记为通过验证。</div></template>
