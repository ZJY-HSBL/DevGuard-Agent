<script setup lang="ts">
import { computed,onMounted,ref,watch } from 'vue'
import { useRoute } from 'vue-router'
import { Refresh,Sunny,Moon } from '@element-plus/icons-vue'
import { useAppStore } from '@/stores'
import StatusBadge from '@/components/StatusBadge.vue'
import './styles/workspace.css'
import './styles/product.css'
const store=useAppStore(),route=useRoute()
const theme=ref(localStorage.getItem('devguard-theme')==='dark'?'dark':'light')
watch(theme,v=>{document.documentElement.dataset.theme=v;document.documentElement.classList.toggle('dark',v==='dark');localStorage.setItem('devguard-theme',v)},{immediate:true})
const groups=[
 {to:'/',label:'工作区',paths:['/','/tasks','/tests','/patches']},
 {to:'/repositories',label:'项目',paths:['/repositories','/code','/knowledge']},
 {to:'/history',label:'历史',paths:['/history','/logs']},
 {to:'/benchmarks',label:'评测',paths:['/benchmarks']},
 {to:'/settings',label:'设置',paths:['/settings']}
]
const current=computed(()=>groups.find(g=>g.paths.includes(route.path))?.to)
onMounted(()=>store.refreshAll())
</script>
<template>
<a class="skip-link" href="#main-content">跳至工作区</a>
<div class="product-shell">
<header class="product-header"><router-link to="/" class="wordmark">Reforge<span>.</span></router-link>
<nav aria-label="主导航" class="product-nav"><router-link v-for="g in groups" :key="g.to" :to="g.to" :class="{current:current===g.to}">{{g.label}}</router-link></nav>
<div class="product-controls"><StatusBadge :value="store.health?.provider_mode||store.health?.mode"/><button class="btn icon ghost" aria-label="刷新数据" @click="store.refreshAll()"><el-icon><Refresh/></el-icon></button><button class="btn icon ghost" :aria-label="theme==='dark'?'切换浅色主题':'切换深色主题'" @click="theme=theme==='dark'?'light':'dark'"><el-icon><component :is="theme==='dark'?Sunny:Moon"/></el-icon></button></div></header>
<main id="main-content" class="product-content" :class="{'wide-content':route.path==='/code'||route.path==='/patches'}"><div v-if="store.error" class="notice error row spread" role="alert"><span>{{store.error}}</span><button class="btn small" @click="store.refreshAll()">重试</button></div><router-view/></main>
<footer class="product-footer"><span>Reforge / Software repair workspace</span><span>{{store.health?'API 已连接 · '+store.health.version:'API 未连接'}} · Docker {{store.health?(store.health.docker_available?'就绪':'不可用'):'未知'}}</span><router-link to="/settings">运行配置</router-link></footer>
</div>
</template>
