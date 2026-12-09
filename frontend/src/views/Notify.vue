<template>
  <div class="page">
    <el-card class="card">
      <template #header>通知设置</template>

      <el-alert v-if="!cfg.smtp_configured" type="warning" :closable="false"
                style="margin-bottom: 16px" title="服务端 SMTP 未配置，邮件无法发送" />

      <el-form :model="cfg" label-width="120px">
        <el-form-item label="启用通知">
          <el-switch v-model="cfg.enabled" />
        </el-form-item>

        <el-form-item label="接收邮箱">
          <el-input v-model="cfg.email" placeholder="xxx@xxx.com" style="max-width: 320px" />
        </el-form-item>

        <el-form-item label="通知事件">
          <el-checkbox-group v-model="cfg.events">
            <el-checkbox v-for="e in cfg.all_events" :key="e" :value="e">
              {{ cfg.event_titles[e] || e }}
            </el-checkbox>
          </el-checkbox-group>
          <div class="hint">留空表示订阅全部事件</div>
        </el-form-item>

        <el-form-item>
          <el-button type="primary" :loading="saving" @click="save">保存</el-button>
          <el-button :loading="testing" @click="test">发送测试邮件</el-button>
        </el-form-item>
      </el-form>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const cfg = ref({ enabled: true, email: '', events: [], all_events: [], event_titles: {}, smtp_configured: false })
const saving = ref(false)
const testing = ref(false)

async function load() {
  cfg.value = await api.notifyGet()
}

async function save() {
  saving.value = true
  try {
    await api.notifyUpdate({ enabled: cfg.value.enabled, email: cfg.value.email, events: cfg.value.events })
    ElMessage.success('已保存')
  } finally {
    saving.value = false
  }
}

async function test() {
  if (!cfg.value.email) return ElMessage.warning('请先填写邮箱')
  testing.value = true
  try {
    const r = await api.notifyTest()
    ElMessage.success(r.message)
  } finally {
    testing.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.hint { color: #909399; font-size: 12px; margin-top: 4px; }
</style>
