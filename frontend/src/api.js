import axios from 'axios'
import { ElMessage } from 'element-plus'

const http = axios.create({ baseURL: '', timeout: 30000 })

http.interceptors.request.use((cfg) => {
  const token = localStorage.getItem('token')
  if (token) cfg.headers.Authorization = `Bearer ${token}`
  return cfg
})

http.interceptors.response.use(
  (r) => r.data,
  (err) => {
    const status = err.response?.status
    const detail = err.response?.data?.detail || err.message
    if (status === 401) {
      localStorage.removeItem('token')
      localStorage.removeItem('user')
      if (location.pathname !== '/login') location.href = '/login'
    }
    ElMessage.error(typeof detail === 'string' ? detail : JSON.stringify(detail))
    return Promise.reject(err)
  }
)

export default http

export const api = {
  // 认证
  register: (d) => http.post('/api/auth/register', d),
  login: (d) => http.post('/api/auth/login', d),
  me: () => http.get('/api/auth/me'),

  // 凭证
  credStatus: () => http.get('/api/credentials'),
  credSubmit: (d) => http.post('/api/credentials', d),
  credCheck: () => http.post('/api/credentials/check'),
  credUnbind: () => http.delete('/api/credentials'),
  libs: () => http.get('/api/credentials/libs'),
  layout: (libId) => http.get(`/api/credentials/libs/${libId}/layout`),

  // 任务
  tasks: () => http.get('/api/tasks'),
  taskCreate: (d) => http.post('/api/tasks', d),
  taskGet: (id) => http.get(`/api/tasks/${id}`),
  taskUpdate: (id, d) => http.put(`/api/tasks/${id}`, d),
  taskDelete: (id) => http.delete(`/api/tasks/${id}`),
  taskRun: (id) => http.post(`/api/tasks/${id}/run`),
  taskRuns: (id, limit = 20) => http.get(`/api/tasks/${id}/runs`, { params: { limit } }),

  // 通知
  notifyGet: () => http.get('/api/notify'),
  notifyUpdate: (d) => http.put('/api/notify', d),
  notifyTest: () => http.post('/api/notify/test'),

  // 管理
  adminDashboard: () => http.get('/api/admin/dashboard'),
  adminUsers: () => http.get('/api/admin/users'),
  adminUserUpdate: (id, d) => http.put(`/api/admin/users/${id}`, d),
  adminTasks: () => http.get('/api/admin/tasks'),
  adminRuns: (limit = 50) => http.get('/api/admin/runs', { params: { limit } }),
  adminAudit: (limit = 100) => http.get('/api/admin/audit', { params: { limit } }),
  adminReservations: (limit = 50) => http.get('/api/admin/reservations', { params: { limit } }),
  health: () => http.get('/api/health')
}
