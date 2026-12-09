<template>
  <div class="page">
    <el-card class="card">
      <template #header>
        <div class="hd">
          <span>用户管理</span>
          <el-button size="small" @click="load">刷新</el-button>
        </div>
      </template>

      <el-table :data="users" v-loading="loading">
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="username" label="用户名" width="140" />
        <el-table-column prop="email" label="邮箱" min-width="170" show-overflow-tooltip />
        <el-table-column label="图书馆账号" min-width="180">
          <template #default="{ row }">
            <span v-if="row.bound">{{ row.student_name }}（{{ row.student_no }}）</span>
            <el-tag v-else type="info" size="small">未绑定</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="凭证" width="140">
          <template #default="{ row }">
            <el-tag v-if="row.bound" :type="hType(row.credential_health)" size="small">
              {{ hText(row.credential_health) }}
              <template v-if="row.remaining_minutes != null">
                {{ row.remaining_minutes.toFixed(0) }}m
              </template>
            </el-tag>
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column label="来源" width="90">
          <template #default="{ row }">
            {{ row.credential_source === 'auto' ? '自动' : (row.credential_source === 'manual' ? '手动' : '-') }}
          </template>
        </el-table-column>
        <el-table-column prop="task_count" label="任务" width="70" />
        <el-table-column label="管理员" width="90">
          <template #default="{ row }">
            <el-switch v-model="row.is_admin" @change="upd(row)" />
          </template>
        </el-table-column>
        <el-table-column label="启用" width="90">
          <template #default="{ row }">
            <el-switch v-model="row.is_active" @change="upd(row)" />
          </template>
        </el-table-column>
        <el-table-column label="注册时间" width="170">
          <template #default="{ row }">{{ fmt(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <el-button link type="warning" @click="resetPwd(row)">重置密码</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../../api'

const users = ref([])
const loading = ref(false)

function hType(h) {
  return { ok: 'success', expiring: 'warning', expired: 'danger', invalid: 'danger', unknown: 'info' }[h] || 'info'
}
function hText(h) {
  return { ok: '正常', expiring: '将过期', expired: '已过期', invalid: '无效', unknown: '未检查' }[h] || h
}
function fmt(v) {
  return v ? new Date(v).toLocaleString('zh-CN', { hour12: false }) : '-'
}

async function load() {
  loading.value = true
  try {
    users.value = await api.adminUsers()
  } finally {
    loading.value = false
  }
}

async function upd(row) {
  try {
    await api.adminUserUpdate(row.id, { is_active: row.is_active, is_admin: row.is_admin })
    ElMessage.success('已更新')
  } catch {
    await load()
  }
}

async function resetPwd(row) {
  const { value } = await ElMessageBox.prompt(`为 ${row.username} 设置新密码`, '重置密码', {
    inputType: 'password',
    inputPattern: /.{6,}/,
    inputErrorMessage: '至少 6 位'
  })
  await api.adminUserUpdate(row.id, { reset_password: value })
  ElMessage.success('密码已重置')
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; justify-content: space-between; align-items: center; }
</style>
