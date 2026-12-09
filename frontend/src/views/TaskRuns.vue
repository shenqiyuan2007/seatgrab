<template>
  <div class="page">
    <el-card class="card">
      <template #header>
        <div class="hd">
          <span>执行记录</span>
          <el-button size="small" @click="load">刷新</el-button>
        </div>
      </template>

      <el-table :data="runs" v-loading="loading" empty-text="暂无执行记录">
        <el-table-column type="expand">
          <template #default="{ row }">
            <pre class="log">{{ (row.log || []).join('\n') || '无日志' }}</pre>
          </template>
        </el-table-column>
        <el-table-column label="开始时间" width="180">
          <template #default="{ row }">{{ fmt(row.started_at) }}</template>
        </el-table-column>
        <el-table-column label="耗时" width="100">
          <template #default="{ row }">{{ dur(row) }}</template>
        </el-table-column>
        <el-table-column label="结果" width="110">
          <template #default="{ row }">
            <el-tag :type="resType(row.result)" size="small">{{ resText(row.result) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="attempts" label="尝试次数" width="90" />
        <el-table-column prop="lib_name" label="自习室" min-width="140" />
        <el-table-column prop="seat_name" label="座位" width="80" />
        <el-table-column prop="message" label="最后消息" min-width="240" show-overflow-tooltip />
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'

const route = useRoute()
const runs = ref([])
const loading = ref(false)

function resType(r) {
  return { success: 'success', notify_only: 'success', failed: 'danger',
           captcha: 'warning', skipped: 'info' }[r] || 'info'
}
function resText(r) {
  return { success: '成功', notify_only: '已提醒', failed: '失败',
           captcha: '需验证码', skipped: '已跳过' }[r] || (r || '-')
}
function fmt(v) {
  return v ? new Date(v).toLocaleString('zh-CN', { hour12: false }) : '-'
}
function dur(row) {
  if (!row.started_at || !row.ended_at) return '-'
  const s = (new Date(row.ended_at) - new Date(row.started_at)) / 1000
  return s < 60 ? s.toFixed(1) + 's' : (s / 60).toFixed(1) + 'min'
}

async function load() {
  loading.value = true
  try {
    runs.value = await api.taskRuns(route.params.id, 50)
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; justify-content: space-between; align-items: center; }
.log { background: #1e1e1e; color: #d4d4d4; padding: 12px; border-radius: 4px;
       font-size: 12px; line-height: 1.6; max-height: 360px; overflow: auto; margin: 0; }
</style>
