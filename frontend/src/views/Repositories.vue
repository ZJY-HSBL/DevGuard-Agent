<template>
  <div>
    <div class="panel">
      <h3>导入仓库</h3>
      <el-form :inline="true" :model="form" label-width="90px">
        <el-form-item label="名称">
          <el-input v-model="form.name" placeholder="display name" />
        </el-form-item>
        <el-form-item label="来源">
          <el-select v-model="form.source_type" style="width: 120px">
            <el-option label="本地路径" value="local" />
            <el-option label="GitHub" value="github" />
          </el-select>
        </el-form-item>
        <el-form-item label="路径/URL">
          <el-input v-model="form.source_uri" placeholder="/path 或 https://github.com/owner/repo" style="width: 360px" />
        </el-form-item>
        <el-form-item label="Commit">
          <el-input v-model="form.commit" placeholder="可选，默认 HEAD" style="width: 160px" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="submitting" @click="submit">导入</el-button>
        </el-form-item>
      </el-form>
      <el-alert v-if="message" :title="message" :type="msgType" show-icon />
    </div>

    <div class="panel" style="margin-top: 18px">
      <h3>仓库列表</h3>
      <el-table :data="store.repositories" size="small" empty-text="暂无仓库">
        <el-table-column prop="name" label="名称" />
        <el-table-column prop="source_type" label="来源" width="100" />
        <el-table-column prop="default_commit" label="Commit" width="140">
          <template #default="{ row }">{{ row.default_commit?.slice(0, 10) || '--' }}</template>
        </el-table-column>
        <el-table-column prop="indexed" label="已索引" width="90" />
        <el-table-column label="操作" width="120">
          <template #default="{ row }">
            <el-button link type="primary" @click="goTasks(row.id)">创建任务</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '@/api'
import { useAppStore } from '@/stores'

const store = useAppStore()
const router = useRouter()
const form = reactive({ name: '', source_type: 'local', source_uri: '', commit: '' })
const submitting = ref(false)
const message = ref('')
const msgType = ref<'success' | 'error'>('success')

async function submit() {
  submitting.value = true
  message.value = ''
  try {
    await api.importRepository({
      name: form.name, source_type: form.source_type, source_uri: form.source_uri,
      commit: form.commit || undefined,
    })
    msgType.value = 'success'
    message.value = '导入成功'
    await store.refreshRepositories()
    form.name = ''; form.source_uri = ''
  } catch (e) {
    msgType.value = 'error'
    message.value = String(e)
  } finally {
    submitting.value = false
  }
}

function goTasks(id: string) {
  router.push({ path: '/tasks', query: { repository_id: id } })
}
</script>
