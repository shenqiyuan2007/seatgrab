<template>
  <div class="page">
    <el-card class="card">
      <template #header>
        <div class="hd">
          <span>我的抢座任务</span>
          <el-button type="primary" size="small" @click="$router.push('/tasks/new')">
            新建任务
          </el-button>
        </div>
      </template>

      <el-alert v-if="!bound" type="warning" :closable="false" style="margin-bottom: 16px"
        title="你还没有绑定图书馆凭证，任务无法执行">
        <el-button link type="primary" @click="$router.push('/bind')">去绑定 ›</el-button>
      </el-alert>

      <el-table :data="tasks" v-loading="loading" empty-text="还没有任务">
        <el-table-column prop="name" label="名称" min-width="140" />
        <el-table-column label="自习室" min-width="200">
          <template #default="{ row }">
            <el-tag v-for="t in row.targets" :key="t.lib_id" size="small" style="margin-right: 4px">
              {{ t.name || t.lib_id }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="时段" width="180">
          <template #default="{ row }">
            {{ row.start_time }} - {{ row.end_time }}
          </template>
        </el-table-column>
        <el-table-column label="模式" width="90">
          <template #default="{ row }">
            <el-tag :type="row.mode === 'reserve' ? 'danger' : 'success'" size="small">
              {{ row.mode === 'reserve' ? '占座' : '只提醒' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="重复" width="90">
          <template #default="{ row }">
            {{ { daily: '每天', weekdays: '工作日', once: '仅一次' }[row.repeat_rule] }}
          </template>
        </el-table-column>
        <el-table-column label="上次结果" width="120">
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
            <el-switch v-model="row.enabled" @change="toggle(row)" />
          </template>
        </el-table-column>
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="$router.push(`/tasks/${row.id}/edit`)">编辑</el-button>
            <el-button link type="success" @click="runNow(row)">立即执行</el-button>
            <el-button link @click="$router.push(`/tasks/${row.id}/runs`)">日志</el-button>
            <el-button link type="danger" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'

const tasks = ref([])
const loading = ref(false)
const bound = ref(true)

function resType(r) {
  return { success: 'success', notify_only: 'success', failed: 'danger',
           captcha: 'warning', skipped: 'info' }[r] || 'info'
}
function resText(r) {
  return { success: '成功', notify_only: '已提醒', failed: '失败',
           captcha: '需验证码', skipped: '已跳过' }[r] || r
}
function fmt(v) {
  return v ? new Date(v).toLocaleString('zh-CN', { hour12: false }) : '-'
}

async function load() {
  loading.value = true
  try {
    tasks.value = await api.tasks()
    const st = await api.credStatus()
    bound.value = st.bound
  } finally {
    loading.value = false
  }
}

async function toggle(row) {
  try {
    await api.taskUpdate(row.id, { enabled: row.enabled })
    ElMessage.success(row.enabled ? '已启用' : '已暂停')
  } catch {
    row.enabled = !row.enabled
  }
  await load()
}

async function runNow(row) {
  await api.taskRun(row.id)
  ElMessage.success('已加入执行队列')
}

async function remove(row) {
  await ElMessageBox.confirm(`确定删除任务「${row.name}」？`, '确认', { type: 'warning' })
  await api.taskDelete(row.id)
  ElMessage.success('已删除')
  await load()
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; justify-content: space-between; align-items: center; }
</style>
