<template>
  <div class="page">
    <el-card class="card">
      <template #header>{{ isEdit ? '编辑任务' : '新建任务' }}</template>

      <el-form :model="form" label-width="120px">
        <el-form-item label="任务名称" required>
          <el-input v-model="form.name" placeholder="例如：早八抢座" style="max-width: 320px" />
        </el-form-item>

        <el-form-item label="目标自习室" required>
          <div class="targets">
            <div v-for="(t, i) in form.targets" :key="i" class="target">
              <div class="t-head">
                <el-tag type="primary">{{ i + 1 }}</el-tag>
                <span class="t-name">{{ t.name || t.lib_id }}</span>
                <span class="t-stat" v-if="t._stat">{{ t._stat }}</span>
                <div class="spacer" />
                <el-button size="small" @click="move(i, -1)" :disabled="i === 0">上移</el-button>
                <el-button size="small" @click="move(i, 1)" :disabled="i === form.targets.length - 1">下移</el-button>
                <el-button size="small" type="danger" plain @click="form.targets.splice(i, 1)">移除</el-button>
              </div>

              <div class="wishes">
                <span class="label">志愿座位：</span>
                <el-tag v-for="(w, wi) in t.wishes" :key="wi" closable size="small"
                        @close="t.wishes.splice(wi, 1)">
                  {{ w.seat_name }}
                </el-tag>
                <el-input v-model="t._input" size="small" style="width: 110px"
                          placeholder="座位号" @keyup.enter="addWish(t)" />
                <el-button size="small" @click="addWish(t)">添加</el-button>
                <el-button size="small" type="primary" plain @click="openPicker(t)">
                  从座位图挑选
                </el-button>
              </div>
            </div>

            <el-select v-model="pickLib" placeholder="选择自习室加入" style="width: 320px"
                       @change="addTarget">
              <el-option v-for="L in libs" :key="L.lib_id"
                         :label="`${L.lib_name} (${L.lib_floor}) 空${L.lib_rt.seats_has}/${L.lib_rt.seats_total}`"
                         :value="L.lib_id" />
            </el-select>
            <el-button :loading="loadingLibs" @click="loadLibs">刷新列表</el-button>
          </div>
          <div class="hint">
            按顺序尝试：前面的自习室优先。空座充足时严格按志愿挑座位，空座稀少时直接抢任意空座。
          </div>
        </el-form-item>

        <el-form-item label="执行时段">
          <el-input v-model="form.start_time" style="width: 130px" placeholder="05:59:30" />
          <span style="margin: 0 10px">至</span>
          <el-input v-model="form.end_time" style="width: 130px" placeholder="06:10:00" />
          <span class="hint" style="margin-left: 12px">本地时间，24 小时制 HH:MM:SS</span>
        </el-form-item>

        <el-form-item label="提前量">
          <el-input-number v-model="form.lead_ms" :min="0" :max="60000" :step="100" />
          <span class="hint" style="margin-left: 8px">毫秒，提前多少毫秒开始轮询</span>
        </el-form-item>

        <el-form-item label="轮询间隔">
          <el-input-number v-model="form.poll_interval_ms" :min="200" :max="60000" :step="50" />
          <span class="hint" style="margin-left: 8px">毫秒，越小越快但更容易被风控</span>
        </el-form-item>

        <el-form-item label="重复">
          <el-radio-group v-model="form.repeat_rule">
            <el-radio value="daily">每天</el-radio>
            <el-radio value="weekdays">工作日</el-radio>
            <el-radio value="once">仅一次</el-radio>
          </el-radio-group>
          <el-date-picker v-if="form.repeat_rule === 'once'" v-model="form.once_date"
                          type="date" value-format="YYYY-MM-DD" style="margin-left: 12px" />
        </el-form-item>

        <el-form-item label="模式">
          <el-radio-group v-model="form.mode">
            <el-radio value="reserve">占座（自动提交预约）</el-radio>
            <el-radio value="notify">只提醒（发现空座通知，不提交）</el-radio>
          </el-radio-group>
        </el-form-item>

        <el-form-item label="最大尝试">
          <el-input-number v-model="form.max_retry" :min="0" :max="100000" />
          <span class="hint" style="margin-left: 8px">0 = 不限次数</span>
        </el-form-item>

        <el-form-item label="成功后停止">
          <el-switch v-model="form.stop_on_success" />
        </el-form-item>

        <el-form-item>
          <el-button type="primary" :loading="saving" @click="save">保存</el-button>
          <el-button @click="$router.back()">取消</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-dialog v-model="picker.show" title="挑选志愿座位" width="860px">
      <div v-loading="picker.loading">
        <div class="picker-hd">
          <span>{{ picker.libName }}</span>
          <el-tag type="success">空座 {{ picker.freeCount }} 个</el-tag>
          <span class="hint">点击座位加入志愿，已选中的会高亮</span>
        </div>
        <div class="grid" :style="{ gridTemplateColumns: `repeat(${picker.maxX}, 14px)` }">
          <div v-for="s in picker.seats" :key="s.key"
               class="cell"
               :class="{
                 seat: s.type === 1,
                 free: s.type === 1 && s.seat_status === 0,
                 taken: s.type === 1 && s.seat_status !== 0,
                 chosen: s.type === 1 && chosen(s)
               }"
               :title="s.type === 1 ? `座位 ${s.name} (key=${s.key})` : ''"
               @click="s.type === 1 && toggleSeat(s)">
            <span v-if="s.type === 1">{{ s.name }}</span>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="picker.show = false">完成</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const route = useRoute()
const router = useRouter()
const isEdit = computed(() => !!route.params.id)

const libs = ref([])
const loadingLibs = ref(false)
const pickLib = ref(null)
const saving = ref(false)

const form = reactive({
  name: '',
  targets: [],
  start_time: '05:59:30',
  end_time: '06:10:00',
  lead_ms: 500,
  poll_interval_ms: 300,
  repeat_rule: 'daily',
  once_date: null,
  mode: 'reserve',
  max_retry: 0,
  stop_on_success: true,
  enabled: true
})

const picker = reactive({ show: false, loading: false, seats: [], maxX: 30, libName: '', freeCount: 0, target: null })

async function loadLibs() {
  loadingLibs.value = true
  try {
    const r = await api.libs()
    libs.value = r.libs || []
  } finally {
    loadingLibs.value = false
  }
}

function addTarget(libId) {
  if (!libId) return
  if (form.targets.some(t => t.lib_id === libId)) {
    ElMessage.warning('该自习室已在列表中')
    pickLib.value = null
    return
  }
  const L = libs.value.find(x => x.lib_id === libId)
  form.targets.push({
    lib_id: libId,
    name: L ? `${L.lib_floor} ${L.lib_name}` : String(libId),
    wishes: [],
    _input: '',
    _stat: L ? `空 ${L.lib_rt.seats_has}/${L.lib_rt.seats_total}` : ''
  })
  pickLib.value = null
}

function addWish(t) {
  const v = (t._input || '').trim()
  if (!v) return
  if (t.wishes.some(w => w.seat_name === v)) {
    ElMessage.warning('该座位已在志愿中')
  } else {
    t.wishes.push({ seat_name: v })
  }
  t._input = ''
}

function move(i, d) {
  const j = i + d
  if (j < 0 || j >= form.targets.length) return
  const tmp = form.targets[i]
  form.targets[i] = form.targets[j]
  form.targets[j] = tmp
}

async function openPicker(t) {
  picker.target = t
  picker.show = true
  picker.loading = true
  try {
    const lib = await api.layout(t.lib_id)
    const lay = lib.lib_layout || {}
    picker.seats = lay.seats || []
    picker.maxX = Math.min(lay.max_x || 30, 45)
    picker.libName = `${lib.lib_floor} ${lib.lib_name}`
    picker.freeCount = picker.seats.filter(s => s.type === 1 && s.seat_status === 0).length
  } finally {
    picker.loading = false
  }
}

function chosen(s) {
  return picker.target?.wishes.some(w => w.seat_name === String(s.name))
}
function toggleSeat(s) {
  const t = picker.target
  if (!t) return
  const name = String(s.name)
  const i = t.wishes.findIndex(w => w.seat_name === name)
  if (i >= 0) t.wishes.splice(i, 1)
  else t.wishes.push({ seat_name: name })
}

async function save() {
  if (!form.name) return ElMessage.warning('请填写任务名称')
  if (!form.targets.length) return ElMessage.warning('请至少选择一个自习室')
  if (form.end_time <= form.start_time) return ElMessage.warning('结束时间必须晚于开始时间')

  const payload = {
    name: form.name,
    targets: form.targets.map(t => ({ lib_id: t.lib_id, name: t.name, wishes: t.wishes })),
    start_time: form.start_time,
    end_time: form.end_time,
    lead_ms: form.lead_ms,
    poll_interval_ms: form.poll_interval_ms,
    repeat_rule: form.repeat_rule,
    once_date: form.once_date,
    mode: form.mode,
    max_retry: form.max_retry,
    stop_on_success: form.stop_on_success,
    enabled: form.enabled
  }

  saving.value = true
  try {
    if (isEdit.value) {
      await api.taskUpdate(route.params.id, payload)
      ElMessage.success('已保存')
    } else {
      await api.taskCreate(payload)
      ElMessage.success('任务已创建')
    }
    router.push('/tasks')
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  await loadLibs()
  if (isEdit.value) {
    const t = await api.taskGet(route.params.id)
    Object.assign(form, t)
    form.targets = (t.targets || []).map(x => ({ ...x, _input: '', _stat: '' }))
  }
})
</script>

<style scoped>
.targets { display: flex; flex-direction: column; gap: 10px; width: 100%; }
.target { border: 1px solid #e4e7ed; border-radius: 6px; padding: 10px 12px; background: #fafafa; }
.t-head { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.t-name { font-weight: 600; }
.t-stat { color: #909399; font-size: 12px; }
.spacer { flex: 1; }
.wishes { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.label { color: #606266; font-size: 13px; }
.hint { color: #909399; font-size: 12px; margin-top: 6px; }
.picker-hd { display: flex; gap: 12px; align-items: center; margin-bottom: 12px; }
.grid { display: grid; gap: 1px; overflow: auto; max-height: 460px; padding: 4px; }
.cell { width: 14px; height: 14px; font-size: 0; border-radius: 2px; }
.seat { background: #f0f2f5; font-size: 0; }
.free { background: #f56c6c; cursor: pointer; }
.taken { background: #dcdfe6; cursor: not-allowed; }
.chosen { outline: 2px solid #409eff; background: #67c23a !important; }
</style>
