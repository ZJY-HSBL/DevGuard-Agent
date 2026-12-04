import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/history', name: 'history', component: () => import('@/views/History.vue'), meta: { title: '任务历史' } },
  { path: '/', name: 'overview', component: () => import('@/views/Overview.vue'), meta: { title: '项目总览' } },
  { path: '/repositories', name: 'repositories', component: () => import('@/views/Repositories.vue'), meta: { title: '仓库管理' } },
  { path: '/tasks', name: 'tasks', component: () => import('@/views/Tasks.vue'), meta: { title: '任务工作台' } },
  { path: '/code', name: 'code', component: () => import('@/views/CodeExplorer.vue'), meta: { title: '代码浏览' } },
  { path: '/tests', name: 'tests', component: () => import('@/views/TestCenter.vue'), meta: { title: '测试中心' } },
  { path: '/patches', name: 'patches', component: () => import('@/views/PatchReview.vue'), meta: { title: '补丁审查' } },
  { path: '/knowledge', name: 'knowledge', component: () => import('@/views/Knowledge.vue'), meta: { title: '知识检索' } },
  { path: '/benchmarks', name: 'benchmarks', component: () => import('@/views/Benchmarks.vue'), meta: { title: '算法评测' } },
  { path: '/logs', name: 'logs', component: () => import('@/views/Logs.vue'), meta: { title: '执行日志' } },
  { path: '/settings', name: 'settings', component: () => import('@/views/Settings.vue'), meta: { title: '系统设置' } },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
})
