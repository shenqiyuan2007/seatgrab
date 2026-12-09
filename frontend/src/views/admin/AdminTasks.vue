<template>
  <div class="page">
    <el-card class="card">
      <template #header>
        <div class="hd">
          <span>任务监控</span>
          <el-button size="small" @click="load">刷新</el-button>
        </div>
      </template>

      <el-table :data="tasks" v-loading="loading" empty-text="暂无任务">
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="username" label="用户" width="130" />
        <el-table-column prop="name" label="任务名" min-width="140" />
        <el-table-column label="自习室" min-width="180">
          <template #default="{ row }">
            <el-tag v-for="t in row.targets" :key="t.lib_id" size="small" style="margin-right: 4px">
              {{ t.name || t.lib_id }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="时段" width="170">
          <template #default="{ row }">{{ row.start_time }} - {{ row.end_time }}</template>
        </el-table-column>
        <el-table-column label="模式" width="90">
          <template #default="{ row }">
            <el-tag :type="row.mode === 'reserve' ? 'danger' : 'success'" size="small">
              {{ row.mode === 'reserve' ? '占座' : '只提醒' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="上次结果" width="110">
          <template #default="{ row }">
            <el-tag v-if="row.last_result" :type="resType(row.last_result)" size="small">
              {{ resText(row.last_result) }}
            </el-tag>
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column label="下次执行" width="170">
          <template #default="{ row }">{{ fmt(row.next_run_at) }}</template>
        </el-table-column>
        <el-table-column label="启用" width="80">
          <template #default="{ row }">
            <el-tag :type="row.enabled ? 'success' : 'info'" size="small">
              {{ row.enabled ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card class="card">
      <template #header>最近执行记录</template>
      <el-table :data="runs" empty-text="暂无记录">
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="username" label="用户" width="130" />
        <el-table-column prop="task_name" label="任务" min-width="140" />
        <el-table-column label="开始" width="170">
          <template #default="{ row }">{{ fmt(row.started_at) }}</template>
        </el-table-column>
        <el-table-column label="结果" width="110">
          <template #default="{ row }">
            <el-tag :type="resType(row.result)" size="small">{{ resText(row.result) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="attempts" label="尝试" width="70" />
        <el-table-column prop="lib_name" label="自习室" min-width="140" />
        <el-table-column prop="seat_name" label="座位" width="80" />
        <el-table-column prop="message" label="消息" min-width="220" show-overflow-tooltip />
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { api } from '../../api'

const tasks = ref([])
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

async function load() {
  loading.value = true
  try {
    tasks.value = await api.adminTasks()
    runs.value = await api.adminRuns(60)
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; justify-content: space-between; align-items: center; }
</style>
