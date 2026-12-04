<script setup lang="ts">
import {ref,computed,onMounted} from 'vue'
import {useRouter} from 'vue-router'
import {api} from '@/api'
import {useAppStore} from '@/stores'
import StatusBadge from '@/components/StatusBadge.vue'
const store=useAppStore(),router=useRouter(),repo=ref(''),goal=ref(''),busy=ref(false),error=ref('')
const recent=computed(()=>store.tasks.slice(0,5))
const actions=[{label:'分析项目结构',goal:'分析仓库结构、关键函数和测试覆盖情况。'},{label:'检查边界条件',goal:'检查边界条件缺陷，收集测试证据。'},{label:'运行修复演示',goal:'演示：修复 average 空输入缺陷'}]
onMounted(async()=>{await store.refreshRepositories();if(!repo.value)repo.value=store.repositories[0]?.id||''})
async function submit(){if(busy.value||!repo.value||!goal.value.trim())return;busy.value=true;error.value='';try{const task=await api.createTask({repository_id:repo.value,goal:goal.value.trim()});await router.push({path:'/tasks',query:{task_id:task.id}})}catch(e){error.value=String(e)}finally{busy.value=false}}
</script>
<template><div class="home-product">
<section class="home-intro"><h1>今天，修复什么？</h1><p>描述一个软件缺陷，从代码证据到可审查的修复。</p></section>
<form class="task-composer" @submit.prevent="submit"><label class="sr-only" for="home-goal">任务目标</label><textarea id="home-goal" v-model="goal" rows="4" required placeholder="描述缺陷、测试需求或代码审查目标…"/><div class="composer-actions"><div class="row wrap"><label class="sr-only" for="home-repo">目标仓库</label><select id="home-repo" v-model="repo" required><option value="">选择仓库</option><option v-for="r in store.repositories" :key="r.id" :value="r.id">{{r.name}}</option></select><router-link to="/repositories" class="subtle-link">导入项目</router-link></div><button class="btn primary" :disabled="busy||!repo||!goal.trim()">{{busy?'提交中…':'启动任务'}} <span aria-hidden="true">↗</span></button></div></form>
<p v-if="error" class="notice error" role="alert">{{error}}</p><p v-if="store.health?.mode==='mock'" class="mode-note">当前为 Mock / Scripted 模式。模型决策是脚本模拟，测试与验证仍需实际执行。</p>
<div class="prompt-actions"><button v-for="a in actions" :key="a.label" class="prompt-action" @click="goal=a.goal">{{a.label}} <span aria-hidden="true">↗</span></button></div>
<section class="recent-section"><div class="row spread section-title"><h2>最近任务</h2><router-link to="/history">查看全部</router-link></div><div v-if="recent.length"><router-link v-for="t in recent" :key="t.id" :to="{path:'/tasks',query:{task_id:t.id}}" class="history-row"><div><strong>{{t.user_goal}}</strong><small>{{store.repositories.find(r=>r.id===t.repository_id)?.name||t.repository_id.slice(0,8)}} · {{t.id.slice(0,8)}}</small></div><StatusBadge :value="t.status"/></router-link></div><p v-else class="muted empty-history">尚无任务。选择仓库并创建第一个任务。</p></section>
</div></template>
