import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '@/api'
import type { Health, Repository, Task } from '@/types'

export const useAppStore = defineStore('app', () => {
  const health = ref<Health | null>(null)
  const repositories = ref<Repository[]>([])
  const tasks = ref<Task[]>([])
  const error = ref<string | null>(null)
  const loading = ref(false)

  async function refreshHealth() {
    try { health.value = await api.health() } catch (e) { error.value = String(e) }
  }
  async function refreshRepositories() {
    loading.value = true
    try { repositories.value = await api.listRepositories() } catch (e) { error.value = String(e) }
    finally { loading.value = false }
  }
  async function refreshTasks() {
    loading.value = true
    try { tasks.value = await api.listTasks() } catch (e) { error.value = String(e) }
    finally { loading.value = false }
  }
  async function refreshAll() {
    error.value = null
    await Promise.all([refreshHealth(), refreshRepositories(), refreshTasks()])
  }
  return { health, repositories, tasks, error, loading, refreshHealth, refreshRepositories, refreshTasks, refreshAll }
})
