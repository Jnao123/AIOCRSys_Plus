<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, Search, CircleCheck } from '@element-plus/icons-vue'
import { zcAPI } from '@/services/api'
import {
  DEFAULT_YEAR, YEAR_OPTIONS, SEMESTER_OPTIONS, ALERT_LEVELS,
  asList, asData, cleanParams, errorText, fullDateTimeText
} from './zc-shared'

const loading = ref(false)
const resolvingId = ref(null)
const alerts = ref([])
const loadError = ref('')
const meta = ref({ classes: [] })
const filters = reactive({
  academic_year: DEFAULT_YEAR,
  semester: 'all',
  resolved: 'false',
  level: '',
  class_name: ''
})

const counts = computed(() => ({
  open: alerts.value.filter(a => !a.resolved).length,
  error: alerts.value.filter(a => a.level === 'error' && !a.resolved).length,
  mismatch: alerts.value.filter(a => a.code === 'MISMATCH' && !a.resolved).length
}))

async function loadMeta() {
  try {
    meta.value = asData(await zcAPI.getMeta(filters.academic_year)) || meta.value
  } catch {
    // 班级筛选失败不影响告警主列表。
  }
}

async function loadAlerts() {
  loading.value = true
  loadError.value = ''
  try {
    const resolved = filters.resolved === '' ? undefined : filters.resolved === 'true'
    alerts.value = asList(await zcAPI.getAlerts(cleanParams({
      academic_year: filters.academic_year,
      semester: filters.semester,
      resolved,
      level: filters.level,
      class_name: filters.class_name,
      limit: 2000
    })))
  } catch (error) {
    loadError.value = errorText(error, '告警加载失败')
    alerts.value = []
  } finally {
    loading.value = false
  }
}

async function resolve(row, resolved = true) {
  resolvingId.value = row.id
  try {
    await zcAPI.resolveAlert(row.id, resolved)
    ElMessage.success(resolved ? '告警已标记解决' : '告警已重新打开')
    await loadAlerts()
  } catch (error) {
    ElMessage.error(errorText(error, '状态更新失败'))
  } finally {
    resolvingId.value = null
  }
}

const levelMeta = (level) => ALERT_LEVELS[level] || { label: level || '未知', type: 'info' }

onMounted(() => {
  loadMeta()
  loadAlerts()
})
</script>

<template>
  <div class="zc-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">DATA QUALITY</p>
        <h1>异常告警</h1>
        <p class="page-subtitle">检查缺少 B、成绩越界、超上限及人工合计值与系统计算不一致等问题。</p>
      </div>
      <el-button :icon="Refresh" :loading="loading" @click="loadAlerts">刷新</el-button>
    </header>

    <el-alert v-if="loadError" :title="loadError" type="error" show-icon :closable="false" class="mb-4" />

    <el-row :gutter="16" class="metric-row">
      <el-col :xs="24" :sm="8"><div class="metric-card"><span>当前列表未解决</span><strong>{{ counts.open }}</strong><small>受当前筛选条件影响</small></div></el-col>
      <el-col :xs="24" :sm="8"><div class="metric-card error"><span>错误级</span><strong>{{ counts.error }}</strong><small>缺成绩、数值非法等</small></div></el-col>
      <el-col :xs="24" :sm="8"><div class="metric-card warning"><span>人工值不一致</span><strong>{{ counts.mismatch }}</strong><small>核对导入原值与计算结果</small></div></el-col>
    </el-row>

    <el-card shadow="never" class="filter-card">
      <el-form inline @submit.prevent="loadAlerts">
        <el-form-item label="学年">
          <el-select v-model="filters.academic_year" filterable allow-create class="year-select" @change="loadMeta">
            <el-option v-for="year in YEAR_OPTIONS" :key="year" :label="year" :value="year" />
          </el-select>
        </el-form-item>
        <el-form-item label="学期">
          <el-select v-model="filters.semester" class="semester-select">
            <el-option v-for="item in SEMESTER_OPTIONS" :key="item.value" v-bind="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="班级">
          <el-select v-model="filters.class_name" clearable filterable placeholder="全部班级" class="class-select">
            <el-option v-for="item in meta.classes || []" :key="item" :label="item" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="级别">
          <el-select v-model="filters.level" clearable placeholder="全部级别" class="level-select">
            <el-option v-for="(item, value) in ALERT_LEVELS" :key="value" :label="item.label" :value="value" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="filters.resolved" class="status-select">
            <el-option label="未解决" value="false" />
            <el-option label="已解决" value="true" />
            <el-option label="全部" value="" />
          </el-select>
        </el-form-item>
        <el-form-item><el-button type="primary" :icon="Search" @click="loadAlerts">查询</el-button></el-form-item>
      </el-form>
    </el-card>

    <el-card shadow="never" class="table-card">
      <template #header><div class="card-title"><span>告警明细</span><span class="muted">重新计算会更新同代码告警；消失的问题自动标记解决</span></div></template>
      <el-table v-loading="loading" :data="alerts" border stripe empty-text="当前条件下没有告警">
        <el-table-column label="级别" width="82" align="center">
          <template #default="{ row }"><el-tag :type="levelMeta(row.level).type" size="small">{{ levelMeta(row.level).label }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="code" label="类型" width="150">
          <template #default="{ row }"><code class="alert-code">{{ row.code }}</code></template>
        </el-table-column>
        <el-table-column label="学生" width="170">
          <template #default="{ row }"><strong>{{ row.student_name || '—' }}</strong><div class="cell-sub">{{ row.student_id }}</div></template>
        </el-table-column>
        <el-table-column prop="message" label="不一致 / 异常信息" min-width="380" show-overflow-tooltip />
        <el-table-column label="产生时间" width="150">
          <template #default="{ row }">{{ fullDateTimeText(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="92" align="center">
          <template #default="{ row }"><el-tag :type="row.resolved ? 'success' : 'warning'" effect="plain">{{ row.resolved ? '已解决' : '待处理' }}</el-tag></template>
        </el-table-column>
        <el-table-column label="操作" width="112" fixed="right" align="center">
          <template #default="{ row }">
            <el-button v-if="!row.resolved" link type="success" :icon="CircleCheck" :loading="resolvingId === row.id" @click="resolve(row, true)">标记解决</el-button>
            <el-button v-else link type="primary" :loading="resolvingId === row.id" @click="resolve(row, false)">重新打开</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<style scoped>
.zc-page { max-width: var(--content-max-width); margin: 0 auto; padding: var(--page-padding); }
.page-heading { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 20px; }
.eyebrow { margin: 0 0 6px; color: var(--color-primary-600); font-size: 11px; font-weight: 700; letter-spacing: .12em; }
.page-heading h1 { margin: 0; font-size: 26px; }
.page-subtitle { margin: 8px 0 0; color: var(--text-secondary); font-size: 13px; }
.mb-4 { margin-bottom: 16px; }
.metric-row { margin-bottom: 16px; }
.metric-row .el-col { margin-bottom: 8px; }
.metric-card { min-height: 106px; padding: 17px 20px; background: #fff; border: 1px solid var(--border-light); border-radius: var(--radius-xl); }
.metric-card span { color: var(--text-secondary); font-size: 12px; }
.metric-card strong { display: block; margin: 7px 0 4px; font-size: 28px; }
.metric-card small { color: var(--text-tertiary); font-size: 11px; }
.metric-card.error strong { color: var(--color-error-600); } .metric-card.warning strong { color: var(--color-warning-600); }
.filter-card, .table-card { border: 1px solid var(--border-light); border-radius: var(--radius-xl); }
.filter-card { margin-bottom: 16px; }
.filter-card :deep(.el-card__body) { padding: 18px 20px 4px; }
.year-select { width: 132px; } .semester-select { width: 120px; } .class-select { width: 150px; } .level-select { width: 120px; } .status-select { width: 120px; }
.card-title { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-weight: 600; }
.muted { color: var(--text-tertiary); font-size: 11px; font-weight: 400; }
.alert-code { padding: 2px 6px; font-size: 11px; color: var(--color-primary-700); background: var(--color-primary-50); }
.cell-sub { color: var(--text-tertiary); font-size: 11px; }
@media (max-width: 768px) { .page-heading h1 { font-size: 22px; } }
</style>
