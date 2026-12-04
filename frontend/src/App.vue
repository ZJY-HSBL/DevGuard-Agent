<template>
  <el-container class="app-shell">
    <el-aside width="220px" class="sidebar">
      <div class="brand">
        <span class="brand-mark">DG</span>
        <span>DevGuard-Agent</span>
      </div>
      <el-menu :default-active="$route.path" router class="side-menu">
        <el-menu-item index="/">
          <span>项目总览</span>
        </el-menu-item>
        <el-menu-item index="/repositories">
          <span>仓库管理</span>
        </el-menu-item>
        <el-menu-item index="/tasks">
          <span>任务工作台</span>
        </el-menu-item>
      </el-menu>
      <div class="side-footer">
        <span class="mode-badge" :class="store.health?.mode">
          {{ store.health?.mode === 'real' ? '真实模型' : 'Mock 模式' }}
        </span>
        <span class="version">v{{ store.health?.version || '--' }}</span>
      </div>
    </el-aside>
    <el-container>
      <el-header class="topbar">
        <span class="page-title">{{ $route.meta.title }}</span>
        <el-button size="small" @click="store.refreshAll()" :loading="store.loading">刷新</el-button>
      </el-header>
      <el-main class="main-content">
        <el-alert v-if="store.error" :title="store.error" type="error" show-icon class="mb" />
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import { useAppStore } from '@/stores'

const store = useAppStore()
onMounted(() => store.refreshAll())
</script>

<style>
:root { --bg: #f5f7fa; --panel: #ffffff; --border: #e4e7ed; }
* { box-sizing: border-box; }
body { margin: 0; font-family: -apple-system, 'Segoe UI', sans-serif; background: var(--bg); color: #1f2329; }
.app-shell { min-height: 100vh; }
.sidebar { background: #1d2129; color: #fff; display: flex; flex-direction: column; }
.brand { display: flex; align-items: center; gap: 10px; padding: 20px 18px; font-weight: 600; border-bottom: 1px solid #2a2e37; }
.brand-mark { display: inline-flex; align-items: center; justify-content: center; width: 30px; height: 30px; background: #4a7cf7; border-radius: 6px; font-size: 13px; }
.side-menu { flex: 1; background: transparent; border-right: none; }
.side-menu .el-menu-item { color: #c9cdd4; }
.side-menu .el-menu-item.is-active { background: #2a3140; color: #fff; }
.side-footer { padding: 16px 18px; border-top: 1px solid #2a2e37; display: flex; flex-direction: column; gap: 8px; }
.mode-badge { font-size: 12px; padding: 3px 8px; border-radius: 4px; align-self: flex-start; }
.mode-badge.mock { background: #7a5c00; color: #ffd666; }
.mode-badge.real { background: #135200; color: #95de64; }
.version { font-size: 11px; color: #86909c; }
.topbar { background: var(--panel); border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; }
.page-title { font-size: 16px; font-weight: 600; }
.main-content { padding: 20px; }
.mb { margin-bottom: 16px; }
.panel { background: var(--panel); border: 1px solid var(--border); border-radius: 6px; padding: 18px; }
.stat-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 14px; }
.stat-card { background: var(--panel); border: 1px solid var(--border); border-radius: 6px; padding: 18px; }
.stat-value { font-size: 28px; font-weight: 700; }
.stat-label { font-size: 12px; color: #86909c; margin-top: 6px; }
.ok { color: #00b42a; }.bad { color: #f53f3f; }
</style>
