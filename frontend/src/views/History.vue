<script setup lang="ts">
import {ref,computed,onMounted} from 'vue'
import {useAppStore} from '@/stores'
import StatusBadge from '@/components/StatusBadge.vue'
const store=useAppStore(),query=ref('')
const tasks=computed(()=>store.tasks.filter(t=>(t.user_goal+' '+t.id+' '+t.status).toLowerCase().includes(query.value.toLowerCase())))
onMounted(()=>store.refreshTasks())
</script>
<template><div class="history-page"><div class="page-head"><div><h1>任务历史</h1><p class="subtitle">继续审查、恢复或查看真实执行记录。</p></div><router-link to="/" class="btn primary">新任务</router-link></div><div class="row spread wrap history-tools"><input v-model="query" class="search-input" aria-label="搜索任务" placeholder="搜索任务、状态或 ID"/><router-link to="/logs">执行日志</router-link></div><div v-if="store.loading" class="loading">加载中…</div><router-link v-for="t in tasks" :key="t.id" :to="{path:'/tasks',query:{task_id:t.id}}" class="history-row"><div><strong>{{t.user_goal}}</strong><small>{{store.repositories.find(r=>r.id===t.repository_id)?.name||t.repository_id.slice(0,8)}} · {{t.id.slice(0,8)}} · {{new Date(t.created_at).toLocaleString()}}</small></div><div class="row"><StatusBadge :value="t.status"/><span class="muted">↗</span></div></router-link><p v-if="!tasks.length&&!store.loading" class="empty">没有匹配的任务。</p></div></template>
