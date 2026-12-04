<script setup lang="ts">
import { ref,computed,onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '@/api'
import { useAppStore } from '@/stores'
import type { CodeFile,SourceFile } from '@/types'
import EmptyState from '@/components/EmptyState.vue'
import SourceViewer from '@/components/SourceViewer.vue'
const store=useAppStore(),route=useRoute(),repo=ref(''),files=ref<CodeFile[]>([]),source=ref<SourceFile|null>(null),selected=ref<CodeFile|null>(null),query=ref(''),error=ref(''),loading=ref(false),line=ref(0)
let generation=0, fileGeneration=0
const filtered=computed(()=>files.value.filter(f=>`${f.path} ${f.symbols.map(s=>s.name).join(' ')}`.toLowerCase().includes(query.value.toLowerCase())))
async function load(){const g=++generation;fileGeneration++;files.value=[];source.value=null;selected.value=null;error.value='';if(!repo.value)return;loading.value=true;try{const r=await api.repoTree(repo.value);if(g===generation)files.value=r.files}catch(e){if(g===generation)error.value=String(e)}finally{if(g===generation)loading.value=false}}
async function open(f:CodeFile){const g=++fileGeneration;error.value='';try{const r=await api.repoFile(repo.value,f.path);if(g===fileGeneration){source.value=r;selected.value=f;line.value=0}}catch(e){if(g===fileGeneration)error.value=String(e)}}
function jump(n:number){line.value=n;document.getElementById('source-line-'+n)?.scrollIntoView({block:'nearest'})}
onMounted(async()=>{await store.refreshRepositories();if(typeof route.query.repository_id==='string')repo.value=route.query.repository_id;else repo.value=store.repositories[0]?.id||'';await load()})
</script>
<template><div><div class="page-head"><div><div class="eyebrow">SOURCE INTELLIGENCE</div><h1>代码浏览</h1><p class="subtitle">只读查看已导入版本的 Python 源文件及 AST 符号。</p></div></div><div v-if="error" class="notice error">{{error}}</div><div class="workspace"><section class="panel"><div class="panel-head"><h2>项目文件</h2></div><div class="panel-body"><div class="field"><label>仓库</label><select v-model="repo" @change="load"><option value="">选择仓库</option><option v-for="r in store.repositories" :key="r.id" :value="r.id">{{r.name}}</option></select></div><input class="search-input" v-model="query" placeholder="文件 / 符号" aria-label="搜索文件"/></div><div v-if="loading" class="loading">加载中…</div><div v-else class="list"><button v-for="f in filtered" :key="f.path" class="list-button mono" :class="{selected:selected?.path===f.path}" @click="open(f)">{{f.path}}<small>{{f.loc}} lines · {{f.symbols.length}} symbols</small></button><EmptyState v-if="!filtered.length" title="暂无文件"/></div></section><section class="panel"><div class="panel-head"><h2 class="mono">{{source?.path||'Source editor'}}</h2><span class="pill">READ ONLY</span></div><SourceViewer v-if="source" :content="source.content" :selected-line="line"/><EmptyState v-else title="选择文件" detail="源码由受限读取接口返回，不执行目标代码。"/></section><section class="panel trace-panel"><div class="panel-head"><h2>AST 符号</h2><span class="muted">{{selected?.symbols.length||0}}</span></div><div class="list"><button v-for="s in selected?.symbols||[]" :key="s.name+s.line" class="list-button" @click="jump(s.line)"><strong class="mono">{{s.name}}</strong><small>{{s.kind}} · L{{s.line}}</small></button><EmptyState v-if="!selected?.symbols.length" title="暂无符号"/></div></section></div></div></template>
