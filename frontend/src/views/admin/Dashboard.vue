<template>
  <div class="page">
    <el-row :gutter="16" class="card">
      <el-col :span="6"><el-card><div class="stat"><div class="num">{{ d.users_total }}</div><div class="lbl">总用户</div></div></el-card></el-col>
      <el-col :span="6"><el-card><div class="stat"><div class="num">{{ d.tasks_enabled }}/{{ d.tasks_total }}</div><div class="lbl">启用任务</div></div></el-card></el-col>
      <el-col :span="6"><el-card><div class="stat"><div class="num">{{ d.success_today }}</div><div class="lbl">今日抢座成功</div></div></el-card></el-col>
      <el-col :span="6"><el-card><div class="stat"><div class="num">{{ d.runs_today }}</div><div class="lbl">今日执行次数</div></div></el-card></el-col>
    </el-row>

    <el-card class="card">
      <template #header>凭证健康度</template>
      <div class="health">
        <div v-for="(v, k) in d.credential_health" :key="k" class="h-item">
          <el-tag :type="hType(k)">{{ hText(k) }}</el-tag>
          <span class="h-num">{{ v }}</span>
        </div>
      </div>
    </el-card>

    <el-card class="card">
      <template #header>采集器状态</template>
      <el-table :data="d.collectors" empty-text="暂无采集器上报（需要运行 collector）">
        <el-table-column prop="name" label="名称" width="140" />
        <el-table-column label="在线" width="100">
          <template #default="{ row }">
            <el-tag :type="row.online ? 'success' : 'danger'" size="small">
              {{ row.online ? '在线' : '离线' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="最近心跳" width="180">
          <template #default="{ row }">{{ fmt(row.last_heartbeat) }} ({{ row.seconds_ago }}s 前)</template>
        </el-table-column>
        <el-table-column label="成功率" width="120">
          <template #default="{ row }">
            {{ row.total_runs ? Math.round(row.total_success / row.total_runs * 100) : 0 }}%
            ({{ row.total_success }}/{{ row.total_runs }})
          </template>
        </el-table-column>
        <el-table-column prop="last_error" label="最近错误" min-width="200" show-overflow-tooltip />
        <el-table-column prop="version" label="版本" width="100" />
      </el-table>
    </el-card>

    <el-card class="card">
      <template #header>引擎状态</template>
      <el-descriptions :column="2" border>
        <el-descriptions-item label="调度器">
          <el-tag :type="d.engine.running ? 'success' : 'danger'">
            {{ d.engine.running ? '运行中' : '未运行' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="已调度任务">{{ d.engine.jobs ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="正在执行">{{ (d.engine.running_tasks || []).join(', ') || '无' }}</el-descriptions-item>
        <el-descriptions-item label="并发上限">{{ d.engine.max_concurrent ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="全局 QPS">{{ d.engine.global_qps ?? '-' }}</el-descriptions-item>
      </el-descriptions>

      <el-table :data="d.engine.next_runs || []" style="margin-top: 12px" empty-text="没有待执行的任务">
        <el-table-column prop="task_id" label="任务 ID" width="100" />
        <el-table-column label="下次执行">
          <template #default="{ row }">{{ fmt(row.next) }}</template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { api } from '../../api'

const d = ref({
  users_total: 0, tasks_total: 0, tasks_enabled: 0, success_today: 0, runs_today: 0,
  credential_health: {}, collectors: [], engine: {}
})

function hType(k) {
  return { ok: 'success', expiring: 'warning', expired: 'danger', invalid: 'danger', unknown: 'info' }[k] || 'info'
}
function hText(k) {
  return { ok: '正常', expiring: '即将过期', expired: '已过期', invalid: '无效', unknown: '未检查' }[k] || k
}
function fmt(v) {
  return v ? new Date(v).toLocaleString('zh-CN', { hour12: false }) : '-'
}

async function load() {
  d.value = await api.adminDashboard()
}

onMounted(load)
</script>

<style scoped>
.stat { text-align: center; }
.num { font-size: 26px; font-weight: 600; color: #303133; }
.lbl { color: #909399; font-size: 13px; margin-top: 4px; }
.health { display: flex; gap: 24px; flex-wrap: wrap; }
.h-item { display: flex; align-items: center; gap: 8px; }
.h-num { font-size: 18px; font-weight: 600; }
</style>
