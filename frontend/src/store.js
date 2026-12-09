import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { api } from './api'

export const useAuth = defineStore('auth', () => {
  const token = ref('')
  const user = ref(null)

  const isLogged = computed(() => !!token.value)
  const isAdmin = computed(() => !!user.value?.is_admin)

  function setAuth(t, u) {
    token.value = t
    user.value = u
    localStorage.setItem('token', t)
    localStorage.setItem('user', JSON.stringify(u))
  }

  function clear() {
    token.value = ''
    user.value = null
    localStorage.removeItem('token')
    localStorage.removeItem('user')
  }

  function restore() {
    const t = localStorage.getItem('token')
    const u = localStorage.getItem('user')
    if (t && u) {
      token.value = t
      try {
        user.value = JSON.parse(u)
      } catch {
        user.value = null
      }
    }
  }

  async function login(username, password) {
    const r = await api.login({ username, password })
    setAuth(r.token, { username: r.username, is_admin: r.is_admin })
    return r
  }

  async function register(payload) {
    const r = await api.register(payload)
    setAuth(r.token, { username: r.username, is_admin: r.is_admin })
    return r
  }

  return { token, user, isLogged, isAdmin, setAuth, clear, restore, login, register }
})
