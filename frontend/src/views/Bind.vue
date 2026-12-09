<template>
  <div class="page">
    <el-card class="card">
      <template #header>
        <div class="hd">
          <span>图书馆凭证绑定</span>
          <el-button size="small" :loading="checking" @click="forceCheck">立即检查</el-button>
        </div>
      </template>

      <el-descriptions v-if="st.bound" :column="2" border>
        <el-descriptions-item label="状态">
          <el-tag :type="healthType(st.health)">{{ healthText(st.health) }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="来源">
          <el-tag :type="st.source === 'auto' ? 'success' : 'info'">
            {{ st.source === 'auto' ? '自动采集' : '手动上传' }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="姓名">{{ st.student_name || '-' }}</el-descriptions-item>
        <el-descriptions-item label="学号">{{ st.student_no || '-' }}</el-descriptions-item>
        <el-descriptions-item label="学校">{{ st.sch_name || '-' }}</el-descriptions-item>
        <el-descriptions-item label="剩余时间">
          <span :class="{ danger: st.remaining_minutes !== null && st.remaining_minutes < 15 }">
            {{ st.remaining_minutes != null ? st.remaining_minutes.toFixed(0) + ' 分钟' : '未知' }}
          </span>
        </el-descriptions-item>
        <el-descriptions-item label="过期时间">{{ fmt(st.jwt_expire_at) }}</el-descriptions-item>
        <el-descriptions-item label="上次检查">{{ fmt(st.last_check_at) }}</el-descriptions-item>
      </el-descriptions>

      <el-empty v-else description="尚未绑定图书馆凭证" />

      <el-alert v-if="st.check_error" type="error" :closable="false" style="margin-top: 12px"
                :title="'检查出错：' + st.check_error" />
      <el-alert v-if="st.deny_deadline" type="warning" :closable="false" style="margin-top: 12px"
                :title="`账号处于禁止预约状态，截止 ${fmt(st.deny_deadline)}`" />
    </el-card>

    <el-card class="card">
      <template #header>上传 / 更新凭证</template>
      <el-alert type="warning" :closable="false" style="margin-bottom: 16px"
        title="凭证约 1 小时后失效，到期需重新获取" />
      <el-form label-position="top">
        <el-form-item label="Cookie（整串，包含 wechatSESS_ID 与 Authorization）">
          <el-input v-model="form.cookie" type="textarea" :rows="5"
                    placeholder="FROM_TYPE=weixin; v=5.5; ...; wechatSESS_ID=xxx; Authorization=eyJ..." />
        </el-form-item>
        <el-form-item label="User-Agent（微信内置浏览器 UA，可留空）">
          <el-input v-model="form.user_agent" type="textarea" :rows="2"
                    placeholder="Mozilla/5.0 (Linux; Android ...) MicroMessenger/8.0.xx" />
        </el-form-item>
        <el-button type="primary" :loading="submitting" @click="submit">提交并验证</el-button>
        <el-button v-if="st.bound" type="danger" plain @click="unbind">解除绑定</el-button>
      </el-form>
    </el-card>

    <el-card class="card">
      <template #header>如何获取 Cookie</template>
      <el-steps direction="vertical" :active="4" finish-status="success">
        <el-step title="手机安装抓包工具">
          <template #description>
            安卓用 Reqable 或 HttpCanary（小黄鸟）；iOS 用 Charles。安装并信任证书。
          </template>
        </el-step>
        <el-step title="手机设置代理指向电脑">
          <template #description>
            手机与电脑同一 Wi-Fi，代理主机填电脑局域网 IP，端口填工具的监听端口。
          </template>
        </el-step>
        <el-step title="微信内打开选座页面">
          <template #description>
            进入「我去图书馆」公众号菜单，正常点进选座页。
          </template>
        </el-step>
        <el-step title="复制请求头里的 Cookie">
          <template #description>
            找到发往 <code>wechat.v2.traceint.com</code> 的请求，复制请求头中的
            <code>Cookie</code> 整串，以及 <code>User-Agent</code>，粘贴到上方表单。
          </template>
        </el-step>
      </el-steps>

      <el-divider />
      <div class="tip">
        <strong>更省事的做法</strong>：管理员可以在电脑上跑「自动采集器」（模拟器 + 脚本），
        定时自动完成上述步骤并回传凭证，无需你手动操作。需要的话联系管理员把你的账号加入自动采集。
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'

const st = ref({ bound: false, health: 'none' })
const form = reactive({ cookie: '', user_agent: '' })
const submitting = ref(false)
const checking = ref(false)

function healthType(h) {
  return { ok: 'success', expiring: 'warning', expired: 'danger', invalid: 'danger', unknown: 'info' }[h] || 'info'
}
function healthText(h) {
  return { ok: '正常', expiring: '即将过期', expired: '已过期', invalid: '无效', unknown: '未检查', none: '未绑定' }[h] || h
}
function fmt(v) {
  if (!v) return '-'
  return new Date(v).toLocaleString('zh-CN', { hour12: false })
}

async function load() {
  st.value = await api.credStatus()
}

async function submit() {
  if (form.cookie.trim().length < 20) return ElMessage.warning('Cookie 太短，请检查')
  submitting.value = true
  try {
    const r = await api.credSubmit({ cookie: form.cookie.trim(), user_agent: form.user_agent.trim() })
    if (r.ok) {
      ElMessage.success(r.message)
      form.cookie = ''
      form.user_agent = ''
    } else {
      ElMessage.error(r.message)
    }
    await load()
  } finally {
    submitting.value = false
  }
}

async function forceCheck() {
  checking.value = true
  try {
    const r = await api.credCheck()
    ElMessage[r.ok ? 'success' : 'error'](r.message)
    await load()
  } finally {
    checking.value = false
  }
}

async function unbind() {
  await ElMessageBox.confirm('解除绑定后，抢座任务将无法执行。确定继续？', '确认', { type: 'warning' })
  await api.credUnbind()
  ElMessage.success('已解除绑定')
  await load()
}

onMounted(load)
</script>

<style scoped>
.hd { display: flex; justify-content: space-between; align-items: center; }
.danger { color: #f56c6c; font-weight: 600; }
.tip { color: #606266; font-size: 13px; line-height: 1.7; }
code { background: #f0f2f5; padding: 1px 5px; border-radius: 3px; font-size: 12px; }
</style>
