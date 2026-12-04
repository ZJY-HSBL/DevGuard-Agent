import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', name: 'overview', component: () => import('@/views/Overview.vue'), meta: { title: '项目总览' } },
  { path: '/repositories', name: 'repositories', component: () => import('@/views/Repositories.vue'), meta: { title: '仓库管理' } },
  { path: '/tasks', name: 'tasks', component: () => import('@/views/Tasks.vue'), meta: { title: '任务工作台' } },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
})
