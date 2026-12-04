<template>
  <div>
    <div class="stat-grid">
      <div class="stat-card">
        <div class="stat-value">{{ store.repositories.length }}</div>
        <div class="stat-label">导入仓库</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{{ store.tasks.length }}</div>
        <div class="stat-label">Agent 任务</div>
      </div>
      <div class="stat-card">
        <div class="stat-value" :class="store.health?.docker_available ? 'ok' : 'bad'">
          {{ store.health?.docker_available ? '就绪' : '不可用' }}
        </div>
        <div class="stat-label">Docker 沙箱</div>
      </div>
      <div class="stat-card">
        <div class="stat-value" :class="store.health?.database_ok ? 'ok' : 'bad'">
          {{ store.health?.database_ok ? '正常' : '异常' }}
        </div>
        <div class="stat-label">数据库</div>
      </div>
    </div>

    <div class="panel" style="margin-top: 18px">
      <h3>近期任务</h3>
      <el-table :data="store.tasks.slice(0, 10)" size="small" empty-text="暂无任务，请到仓库管理导入项目并创建任务">
        <el-table-column prop="id" label="任务 ID" width="120" />
        <el-table-column prop="user_goal" label="目标" />
        <el-table-column prop="status" label="状态" width="180" />
        <el-table-column prop="mode" label="模式" width="90" />
        <el-table-column prop="step_count" label="步数" width="70" />
      </el-table>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useAppStore } from '@/stores'
const store = useAppStore()
</script>
