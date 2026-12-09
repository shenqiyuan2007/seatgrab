<template>
  <el-container class="layout">
    <el-header class="hd">
      <div class="brand" @click="$router.push('/tasks')">图书馆抢座助手</div>
      <el-menu
        v-if="auth.isLogged"
        mode="horizontal"
        :ellipsis="false"
        :default-active="active"
        router
        class="menu"
      >
        <el-menu-item index="/tasks">我的任务</el-menu-item>
        <el-menu-item index="/bind">凭证绑定</el-menu-item>
        <el-menu-item index="/notify">通知设置</el-menu-item>
        <el-sub-menu v-if="auth.isAdmin" index="admin">
          <template #title>管理面板</template>
          <el-menu-item index="/admin">总览</el-menu-item>
          <el-menu-item index="/admin/users">用户管理</el-menu-item>
          <el-menu-item index="/admin/tasks">任务监控</el-menu-item>
          <el-menu-item index="/admin/audit">审计日志</el-menu-item>
        </el-sub-menu>
      </el-menu>
      <div class="spacer" />
      <template v-if="auth.isLogged">
        <el-tag v-if="auth.isAdmin" type="danger" effect="dark" style="margin-right: 12px">
          管理员
        </el-tag>
        <span class="uname">{{ auth.user?.username }}</span>
        <el-button link type="danger" @click="logout">退出</el-button>
      </template>
    </el-header>

    <el-main class="main">
      <router-view />
    </el-main>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuth } from './store'

const auth = useAuth()
const route = useRoute()
const router = useRouter()

const active = computed(() => {
  if (route.path.startsWith('/admin')) return route.path
  return route.path
})

function logout() {
  auth.clear()
  router.push('/login')
}
</script>

<style>
html, body, #app { height: 100%; margin: 0; }
body { font-family: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif; }
.layout { height: 100%; }
.hd {
  display: flex; align-items: center; gap: 20px;
  border-bottom: 1px solid #e4e7ed; background: #fff; padding: 0 20px;
}
.brand { font-weight: 600; font-size: 17px; cursor: pointer; color: #409eff; }
.menu { border-bottom: none; flex: 0 1 auto; }
.spacer { flex: 1; }
.uname { margin-right: 12px; color: #606266; font-size: 14px; }
.main { background: #f5f7fa; padding: 24px; }
.page { max-width: 1100px; margin: 0 auto; }
.card { margin-bottom: 16px; }
</style>
