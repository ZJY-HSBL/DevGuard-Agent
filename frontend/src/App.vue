<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Grid, FolderOpened, Operation, Document, CircleCheck, EditPen, Collection, DataAnalysis, Tickets, Setting, Refresh, Sunny, Moon, Lock } from '@element-plus/icons-vue'
import { useAppStore } from '@/stores'
import StatusBadge from '@/components/StatusBadge.vue'
import './styles/workspace.css'
const store = useAppStore(), route = useRoute()
const theme = ref(localStorage.getItem('devguard-theme') === 'dark' ? 'dark' : 'light')
watch(theme, v => { document.documentElement.dataset.theme=v; document.documentElement.classList.toggle('dark',v==='dark'); localStorage.setItem('devguard-theme',v) }, {immediate:true})
const groups = [ { name:'工作区', items:[{to:'/',label:'项目总览',icon:Grid},{to:'/repositories',label:'仓库管理',icon:FolderOpened},{to:'/tasks',label:'Agent 工作台',icon:Operation}] }, {name:'工程工具', items:[{to:'/code',label:'代码浏览',icon:Document},{to:'/tests',label:'测试中心',icon:CircleCheck},{to:'/patches',label:'补丁审查',icon:EditPen},{to:'/knowledge',label:'知识检索',icon:Collection},{to:'/benchmarks',label:'算法评测',icon:DataAnalysis}]}, {name:'系统',items:[{to:'/logs',label:'执行日志',icon:Tickets},{to:'/settings',label:'系统设置',icon:Setting}]} ]
onMounted(()=>store.refreshAll())
</script>
<template>
<a class="skip-link" href="#main-content">跳至工作区</a><div class="shell"><aside class="rail"><router-link to="/" class="brand"><span class="brandmark"><el-icon><Lock/></el-icon></span><div><strong>DevGuard</strong><small>Agent workspace</small></div></router-link>
  <div v-for="g in groups" :key="g.name"><div class="nav-label">{{g.name}}</div><nav class="nav-group" :aria-label="g.name"><router-link v-for="item in g.items" :key="item.to" :to="item.to" class="nav-link"><el-icon><component :is="item.icon" /></el-icon>{{item.label}}</router-link></nav></div>
  <div class="rail-foot"><div class="row spread"><span class="muted">Runtime</span><StatusBadge :value="store.health?.provider_mode || store.health?.mode"/></div><div class="footer-note">本地开发工作区 / {{store.health?.version ? 'v'+store.health.version : '未连接'}}</div></div>
</aside><main class="main-shell"><header class="topbar"><div class="crumb">Workspace <span class="muted">/</span> <b>{{route.meta.title}}</b></div><div class="row"><span class="row hide-small muted"><StatusBadge :value="store.health?'ok':'blocked'"/>{{store.health?'API 在线':'API 未连接'}}</span><StatusBadge :value="store.health?.provider_mode || store.health?.mode"/><button class="btn icon ghost" title="刷新数据" aria-label="刷新数据" @click="store.refreshAll()" :disabled="store.loading"><el-icon><Refresh/></el-icon></button><button class="btn icon ghost" title="切换主题" :aria-label="theme==='dark'?'切换浅色主题':'切换深色主题'" @click="theme=theme==='dark'?'light':'dark'"><el-icon><component :is="theme==='dark'?Sunny:Moon"/></el-icon></button></div></header><div id="main-content" class="content"><div v-if="store.error" class="notice error row spread"><span>{{store.error}}</span><button class="btn small" @click="store.refreshAll()">重试</button></div><router-view/></div></main></div>
</template>
