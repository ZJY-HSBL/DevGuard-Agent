<script setup lang="ts">
import {computed} from 'vue'
import {highlightPython} from '@/utils/highlight'
const p=defineProps<{content:string;selectedLine?:number}>()
const rows=computed(()=>p.content.split('\n').map(highlightPython))
</script>
<template><div class="source-view"><div v-for="(tokens,i) in rows" :key="i" :id="'source-line-'+(i+1)" class="code-row" :class="{highlight:selectedLine===i+1}"><span class="line-no">{{i+1}}</span><span><span v-for="(token,j) in tokens" :key="j" :class="'tok-'+token.kind">{{token.text}}</span></span></div></div></template>
