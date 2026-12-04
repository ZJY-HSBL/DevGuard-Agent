<script setup lang="ts">
import { computed } from 'vue'
const props = defineProps<{ value?: string | boolean | null }>()
const label = computed(() => typeof props.value === 'boolean' ? (props.value ? 'verified' : 'unverified') : (props.value || 'unknown'))
const tone = computed(() => ['completed','verified','ok','ready','passed','accepted','independently_verified'].includes(label.value) ? 'good' : ['failed','error','rejected','cancelled','interrupted'].includes(label.value) ? 'bad' : ['mock','stub','waiting_approval','unverified','completed_with_caveats','blocked','not_configured'].includes(label.value) ? 'warn' : ['running','queued','created','remote_llm','local_llm','active'].includes(label.value) ? 'active' : '')
</script>
<template><span class="status-text" :class="tone"><svg v-if="tone==='good'" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="m3 8 3 3 7-7"/></svg><svg v-else-if="tone==='bad'" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="m4 4 8 8m0-8-8 8"/></svg><svg v-else-if="tone==='warn'" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M8 2 15 14H1L8 2Z M8 6v4m0 1.5v.5"/></svg><svg v-else-if="tone==='active'" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M2 8h3l2-4 3 8 2-4h2"/></svg>{{ label.replace(/_/g, ' ') }}</span></template>
