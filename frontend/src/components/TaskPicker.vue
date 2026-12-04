<script setup lang="ts">
import { useAppStore } from '@/stores'
const store=useAppStore()
defineProps<{modelValue:string}>()
const emit=defineEmits<{ 'update:modelValue':[value:string] }>()
</script>
<template><div class="field"><label for="task-picker">选择任务</label><select id="task-picker" :value="modelValue" @change="emit('update:modelValue',($event.target as HTMLSelectElement).value)"><option value="">选择已运行任务</option><option v-for="t in store.tasks" :key="t.id" :value="t.id">{{t.user_goal}} · {{t.id.slice(0,8)}}</option></select></div></template>
