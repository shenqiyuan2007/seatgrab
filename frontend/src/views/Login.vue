<template>
  <div class="login-wrap">
    <el-card class="login-card">
      <template #header>
        <div class="title">图书馆抢座助手</div>
      </template>

      <el-tabs v-model="tab">
        <el-tab-pane label="登录" name="login">
          <el-form :model="loginForm" label-position="top" @submit.prevent="doLogin">
            <el-form-item label="用户名">
              <el-input v-model="loginForm.username" autocomplete="username" />
            </el-form-item>
            <el-form-item label="密码">
              <el-input v-model="loginForm.password" type="password" show-password
                        autocomplete="current-password" @keyup.enter="doLogin" />
            </el-form-item>
            <el-button type="primary" class="w-full" :loading="loading" @click="doLogin">
              登录
            </el-button>
          </el-form>
        </el-tab-pane>

        <el-tab-pane label="注册" name="register">
          <el-form :model="regForm" label-position="top">
            <el-form-item label="用户名">
              <el-input v-model="regForm.username" placeholder="3-32 位" />
            </el-form-item>
            <el-form-item label="密码">
              <el-input v-model="regForm.password" type="password" show-password
                        placeholder="至少 6 位" />
            </el-form-item>
            <el-form-item label="邮箱（用于接收通知）">
              <el-input v-model="regForm.email" placeholder="xxx@xxx.com" />
            </el-form-item>
            <el-form-item label="邀请码">
              <el-input v-model="regForm.invite_code" placeholder="向管理员索取" />
            </el-form-item>
            <el-button type="primary" class="w-full" :loading="loading" @click="doRegister">
              注册
            </el-button>
          </el-form>
        </el-tab-pane>
      </el-tabs>
    </el-card>
  </div>
</template>

<script setup>
import { ref, reactive } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuth } from '../store'

const auth = useAuth()
const router = useRouter()
const tab = ref('login')
const loading = ref(false)

const loginForm = reactive({ username: '', password: '' })
const regForm = reactive({ username: '', password: '', email: '', invite_code: '' })

async function doLogin() {
  if (!loginForm.username || !loginForm.password) {
    return ElMessage.warning('请填写用户名和密码')
  }
  loading.value = true
  try {
    await auth.login(loginForm.username, loginForm.password)
    ElMessage.success('登录成功')
    router.push('/tasks')
  } finally {
    loading.value = false
  }
}

async function doRegister() {
  if (!regForm.username || regForm.password.length < 6) {
    return ElMessage.warning('用户名必填，密码至少 6 位')
  }
  loading.value = true
  try {
    await auth.register(regForm)
    ElMessage.success('注册成功')
    router.push('/bind')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-wrap {
  display: flex; justify-content: center; align-items: center;
  min-height: calc(100vh - 120px);
}
.login-card { width: 420px; }
.title { font-size: 18px; font-weight: 600; text-align: center; }
.w-full { width: 100%; }
</style>
