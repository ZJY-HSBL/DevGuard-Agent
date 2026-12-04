<script setup lang="ts">
import { computed } from 'vue'
const props = defineProps<{ value?: string | boolean | null }>()
const label = computed(() => typeof props.value === 'boolean' ? (props.value ? 'verified' : 'unverified') : (props.value || 'unknown'))
const tone = computed(() => ['completed','verified','ok','ready','passed','accepted','independently_verified'].includes(label.value) ? 'good' : ['failed','error','rejected','cancelled','interrupted'].includes(label.value) ? 'bad' : ['mock','stub','waiting_approval','unverified','completed_with_caveats','blocked','not_configured'].includes(label.value) ? 'warn' : ['running','queued','created','remote_llm','local_llm','active'].includes(label.value) ? 'active' : '')
</script>
<template><span class="pill" :class="tone">{{ label.replace(/_/g, ' ') }}</span></template>
