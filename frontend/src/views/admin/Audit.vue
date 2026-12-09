<template>
  <div class="page">
    <el-card class="card">
      <template #header>
        <div class="hd">
          <span>审计日志</span>
          <el-button size="small" @click="load">刷新</el-button>
        </div>
      </template>

      <el-table :data="logs" v-loading="loading" empty-text="暂无日志">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="user_id" label="用户ID" width="90" />
        <el-table-column prop="action" label="动作" width="180" />
        <el-table-column label="详情" min-width="300">
          <template #default="{ row }">
            <code>{{ JSON.stringify(row.detail) }}</code>
          </template>
        </el-table-column>
        <el-table-column prop="ip" label="IP" width="140" />
        <el-table-column label="时间" width="180">
          <template #default="{ row }">{{ fmt(row.created_at) }}</template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { api } from '../../api'

const logs = ref([])
const loading = ref(false)

function fmt(v) {
  return v ? new Date(v).toLocaleString('zh-CN', { hour12: false }) : '-'
}

async function load() {
  loading.value = true
  try {
    logs.value = await api.adminAudit(150)
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; justify-content: space-between; align-items: center; }
code { font-size: 12px; color: #606266; }
</style>
