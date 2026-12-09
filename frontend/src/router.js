import { createRouter, createWebHistory } from 'vue-router'
import { useAuth } from './store'

const routes = [
  { path: '/', redirect: '/tasks' },
  { path: '/login', component: () => import('./views/Login.vue'), meta: { public: true } },
  { path: '/bind', component: () => import('./views/Bind.vue') },
  { path: '/tasks', component: () => import('./views/Tasks.vue') },
  { path: '/tasks/new', component: () => import('./views/TaskEdit.vue') },
  { path: '/tasks/:id/edit', component: () => import('./views/TaskEdit.vue'), props: true },
  { path: '/tasks/:id/runs', component: () => import('./views/TaskRuns.vue'), props: true },
  { path: '/notify', component: () => import('./views/Notify.vue') },
  { path: '/admin', component: () => import('./views/admin/Dashboard.vue'), meta: { admin: true } },
  { path: '/admin/users', component: () => import('./views/admin/Users.vue'), meta: { admin: true } },
  { path: '/admin/tasks', component: () => import('./views/admin/AdminTasks.vue'), meta: { admin: true } },
  { path: '/admin/audit', component: () => import('./views/admin/Audit.vue'), meta: { admin: true } },
  { path: '/:pathMatch(.*)*', redirect: '/tasks' }
]

const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach((to) => {
  const auth = useAuth()
  if (to.meta.public) return true
  if (!auth.isLogged) return { path: '/login' }
  if (to.meta.admin && !auth.isAdmin) return { path: '/tasks' }
  return true
})

export default router
