<script setup lang="ts">
import { FolderOpened } from '@element-plus/icons-vue'
defineProps<{ title: string; detail?: string }>()
</script>
<template><div class="empty"><el-icon><FolderOpened /></el-icon><strong>{{ title }}</strong><div>{{ detail }}</div><slot /></div></template>
