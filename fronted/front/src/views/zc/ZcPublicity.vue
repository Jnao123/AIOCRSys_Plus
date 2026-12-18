<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, View, Promotion } from '@element-plus/icons-vue'
import { useUserStore } from '@/store'
import { zcAPI } from '@/services/api'
import {
  DEFAULT_YEAR, YEAR_OPTIONS, SEMESTER_OPTIONS, CATEGORY_OPTIONS,
  PUBLICITY_STATUS, APPEAL_STATUS, asList, asData, cleanParams,
  errorText, scoreText, fullDateTimeText, dateTimeText
} from './zc-shared'

const userStore = useUserStore()
const isStudent = computed(() => userStore.userInfo.role === 'student')

const loading = ref(false)
const appealsLoading = ref(false)
const starting = ref(false)
const handling = ref(false)
const loadError = ref('')
const publicities = ref([])
const appeals = ref([])
const current = ref(null)
const meta = ref({ classes: [] })
const rules = ref(null)

const filters = reactive({
  academic_year: DEFAULT_YEAR,
  semester: 'all',
  class_name: '',
  status: isStudent.value ? '' : 'pending'
})
const startForm = reactive({ class_name: '', days: 3 })

const appealDialog = ref(false)
const appealForm = reactive({ category: '', reason: '', expected_score: null })
const handleDialog = ref(false)
const handleRow = ref(null)
const handleForm = reactive({ status: 'accepted', reply: '', adjusted_score: null, recalculate: true })

const snapshotVisible = ref(false)
const snapshotLoading = ref(false)
const snapshotRows = ref([])
const snapshotMeta = ref(null)

const canAppeal = computed(() => current.value?.status === 'active')
const pendingAppeals = computed(() => appeals.value.filter(a => a.status === 'pending').length)

const publicityStatus = (status) => PUBLICITY_STATUS[status] || { label: status || '—', type: 'info' }
const appealStatus = (status) => APPEAL_STATUS[status] || { label: status || '—', type: 'info' }

async function loadMeta() {
  try {
    meta.value = asData(await zcAPI.getMeta(filters.academic_year)) || { classes: [] }
  } catch {
    // 不阻塞公示主流程。
  }
}

async function loadRules() {
  try {
    rules.value = asData(await zcAPI.getRules())
    if (rules.value?.publicity_days) startForm.days = rules.value.publicity_days
  } catch {
    // 默认 3 天与后端细则一致，但不以此伪造业务数据。
  }
}

async function loadPublicities() {
  loading.value = true
  loadError.value = ''
  try {
    const params = {
      academic_year: filters.academic_year,
      semester: filters.semester,
      class_name: isStudent.value ? undefined : (filters.class_name || undefined)
    }
    if (isStudent.value) {
      current.value = asData(await zcAPI.getCurrentPublicity(params))
    }
    publicities.value = asList(await zcAPI.getPublicity(params))
  } catch (error) {
    loadError.value = errorText(error, '公示信息加载失败')
    publicities.value = []
    current.value = null
  } finally {
    loading.value = false
  }
}

async function loadAppeals() {
  appealsLoading.value = true
  try {
    appeals.value = asList(await zcAPI.getAppeals(cleanParams({
      academic_year: filters.academic_year,
      semester: filters.semester,
      status: isStudent.value ? undefined : (filters.status || undefined)
    })))
  } catch (error) {
    ElMessage.error(errorText(error, '申诉列表加载失败'))
    appeals.value = []
  } finally {
    appealsLoading.value = false
  }
}

function loadAll() {
  loadPublicities()
  loadAppeals()
}

async function startPublicity() {
  starting.value = true
  try {
    const data = asData(await zcAPI.startPublicity({
      academic_year: filters.academic_year,
      semester: filters.semester,
      class_name: startForm.class_name || null,
      days: startForm.days
    }))
    ElMessage.success(`第 ${data?.round || ''} 轮公示已发起`)
    filters.class_name = startForm.class_name
    await loadPublicities()
    await loadAppeals()
  } catch (error) {
    ElMessage.error(errorText(error, '公示发起失败，请确认已有计算结果'))
  } finally {
    starting.value = false
  }
}

async function closePublicity(row, final) {
  const action = final ? '结束并定稿' : '结束公示'
  try {
    await ElMessageBox.confirm(`确定${action}第 ${row.round} 轮公示吗？`, `${action}确认`, {
      type: 'warning', confirmButtonText: `确认${action}`, cancelButtonText: '取消'
    })
    await zcAPI.closePublicity(row.id, final)
    ElMessage.success(`公示已${final ? '定稿' : '结束'}`)
    await loadPublicities()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(errorText(error, '操作失败'))
  }
}

async function viewSnapshot(row) {
  snapshotMeta.value = row
  snapshotVisible.value = true
  snapshotLoading.value = true
  snapshotRows.value = []
  try {
    snapshotRows.value = asList(await zcAPI.getPublicitySnapshot(row.id))
  } catch (error) {
    ElMessage.error(errorText(error, '公示快照加载失败'))
  } finally {
    snapshotLoading.value = false
  }
}

function openAppeal() {
  appealForm.category = ''
  appealForm.reason = ''
  appealForm.expected_score = null
  appealDialog.value = true
}

async function submitAppeal() {
  if (!appealForm.category) {
    ElMessage.warning('请选择需复核的类别，便于教师定位并调整分数')
    return
  }
  if (appealForm.reason.trim().length < 5) {
    ElMessage.warning('申诉理由至少 5 个字，请说明需复核的项目与依据')
    return
  }
  const expected = appealForm.expected_score === '' || appealForm.expected_score === null
    ? null : Number(appealForm.expected_score)
  try {
    await zcAPI.createAppeal({
      academic_year: filters.academic_year,
      semester: filters.semester,
      category: appealForm.category,
      reason: appealForm.reason.trim(),
      expected_score: Number.isFinite(expected) ? expected : null
    })
    ElMessage.success('申诉已提交，请等待教师处理')
    appealDialog.value = false
    await loadAppeals()
  } catch (error) {
    ElMessage.error(errorText(error, '申诉提交失败'))
  }
}

function openHandle(row) {
  handleRow.value = row
  handleForm.status = 'accepted'
  handleForm.reply = ''
  handleForm.adjusted_score = row.expected_score ?? null
  handleForm.recalculate = true
  handleDialog.value = true
}

async function submitHandle() {
  if (handleForm.reply.trim().length < 2) {
    ElMessage.warning('请填写处理回复（至少 2 个字）')
    return
  }
  handling.value = true
  try {
    const rawAdjusted = handleForm.adjusted_score
    const adjustedNumber = rawAdjusted === '' || rawAdjusted === null || rawAdjusted === undefined
      ? null : Number(rawAdjusted)
    if (handleForm.status === 'accepted' && adjustedNumber !== null && !Number.isFinite(adjustedNumber)) {
      ElMessage.warning('核准加减分必须是有效数字')
      handling.value = false
      return
    }
    const result = asData(await zcAPI.handleAppeal(handleRow.value.id, {
      status: handleForm.status,
      reply: handleForm.reply.trim(),
      adjusted_score: handleForm.status === 'accepted' ? adjustedNumber : null,
      recalculate: handleForm.recalculate
    }))
    ElMessage.success(result?.calculation ? '申诉已处理并完成重算' : '申诉已处理')
    handleDialog.value = false
    await Promise.all([loadAppeals(), loadPublicities()])
  } catch (error) {
    ElMessage.error(errorText(error, '申诉处理失败'))
  } finally {
    handling.value = false
  }
}

onMounted(() => {
  loadMeta()
  loadRules()
  loadAll()
})
</script>

<template>
  <div class="zc-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">PUBLICITY & APPEAL</p>
        <h1>公示与申诉</h1>
        <p class="page-subtitle">
          {{ isStudent ? '查看本班公示快照，并在公示期内提交一次本人申诉。' : '发起多轮公示、留存成绩快照，处理申诉加分并按需重算。' }}
        </p>
      </div>
      <el-button :icon="Refresh" @click="loadAll">刷新</el-button>
    </header>

    <el-alert v-if="loadError" :title="loadError" type="error" show-icon :closable="false" class="mb-4" />

    <el-card v-if="isStudent" shadow="never" class="current-card" :class="{ active: canAppeal }">
      <div class="current-copy">
        <span class="current-label">本班当前 / 最近一轮公示</span>
        <template v-if="current">
          <h2>第 {{ current.round }} 轮 · {{ current.class_name || '全院通用公示' }}</h2>
          <p>
            <el-tag :type="publicityStatus(current.status).type" size="small">{{ publicityStatus(current.status).label }}</el-tag>
            <span>{{ fullDateTimeText(current.start_at) }} 至 {{ fullDateTimeText(current.end_at) }}</span>
          </p>
          <small>快照包含 {{ current.snapshot_count }} 条成绩记录；每轮每人可提交一次申诉。</small>
        </template>
        <el-empty v-else description="暂无公示，请等待教师发起" :image-size="68" />
      </div>
      <div v-if="current" class="current-actions">
        <el-button :icon="View" @click="viewSnapshot(current)">查看公示成绩</el-button>
        <el-button v-if="canAppeal" type="primary" :icon="Promotion" @click="openAppeal">提交申诉</el-button>
        <span v-else-if="current.status === 'active'" class="form-hint">公示期已结束，不能提交申诉</span>
      </div>
    </el-card>

    <el-card v-if="!isStudent" shadow="never" class="start-card">
      <div class="start-copy">
        <h2>发起新一轮公示</h2>
        <p>自动冻结当前筛选范围的计算结果为快照；不选班级则发起全院公示。请先完成计算。</p>
      </div>
      <el-form inline @submit.prevent="startPublicity">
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
        <el-form-item label="公示班级">
          <el-select v-model="startForm.class_name" clearable filterable placeholder="全院 / 不指定" class="class-select">
            <el-option v-for="item in meta.classes || []" :key="item" :label="item" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="天数">
          <el-input-number v-model="startForm.days" :min="1" :max="30" />
        </el-form-item>
        <el-form-item><el-button type="primary" :loading="starting" @click="startPublicity">发起公示</el-button></el-form-item>
      </el-form>
    </el-card>

    <el-card shadow="never" class="table-card">
      <template #header>
        <div class="card-title">
          <span>{{ isStudent ? '本班公示记录' : '公示轮次' }}</span>
          <span v-if="!isStudent" class="muted">申诉待处理 {{ pendingAppeals }} 条</span>
        </div>
      </template>
      <el-table v-loading="loading" :data="publicities" border stripe empty-text="暂无公示记录">
        <el-table-column prop="round" label="轮次" width="72" align="center">
          <template #default="{ row }">第 {{ row.round }} 轮</template>
        </el-table-column>
        <el-table-column prop="class_name" label="范围" min-width="130">
          <template #default="{ row }">{{ row.class_name || '全院' }}</template>
        </el-table-column>
        <el-table-column label="公示时间" min-width="250">
          <template #default="{ row }">{{ fullDateTimeText(row.start_at) }} <span class="time-separator">至</span> {{ fullDateTimeText(row.end_at) }}</template>
        </el-table-column>
        <el-table-column prop="snapshot_count" label="快照人数" width="96" align="center" />
        <el-table-column prop="operator" label="发起人" width="110" />
        <el-table-column label="状态" width="94" align="center">
          <template #default="{ row }"><el-tag :type="publicityStatus(row.status).type" size="small">{{ publicityStatus(row.status).label }}</el-tag></template>
        </el-table-column>
        <el-table-column label="操作" width="230" fixed="right" align="center">
          <template #default="{ row }">
            <el-button link type="primary" :icon="View" @click="viewSnapshot(row)">快照</el-button>
            <template v-if="!isStudent && row.status === 'active'">
              <el-button link type="warning" @click="closePublicity(row, false)">结束</el-button>
              <el-button link type="success" @click="closePublicity(row, true)">定稿</el-button>
            </template>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card shadow="never" class="table-card appeal-card">
      <template #header>
        <div class="card-title">
          <span>{{ isStudent ? '我的申诉' : '申诉处理' }}</span>
          <el-select v-if="!isStudent" v-model="filters.status" clearable placeholder="全部状态" size="small" class="appeal-status" @change="loadAppeals">
            <el-option v-for="(item, value) in APPEAL_STATUS" :key="value" :label="item.label" :value="value" />
          </el-select>
        </div>
      </template>
      <el-table v-loading="appealsLoading" :data="appeals" border stripe empty-text="暂无申诉记录">
        <el-table-column v-if="!isStudent" label="学生" width="160">
          <template #default="{ row }"><strong>{{ row.student_name || '—' }}</strong><div class="cell-sub">{{ row.student_id }}</div></template>
        </el-table-column>
        <el-table-column prop="publicity_id" label="公示轮次ID" width="104" align="center" />
        <el-table-column prop="category" label="复核类别" width="100" align="center">
          <template #default="{ row }">{{ row.category || '总分/其他' }}</template>
        </el-table-column>
        <el-table-column prop="reason" label="申诉理由" min-width="260" show-overflow-tooltip />
        <el-table-column prop="expected_score" label="期望调整分" width="104" align="right">
          <template #default="{ row }">{{ scoreText(row.expected_score) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="92" align="center">
          <template #default="{ row }"><el-tag :type="appealStatus(row.status).type" size="small">{{ appealStatus(row.status).label }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="reply" label="处理回复" min-width="200" show-overflow-tooltip>
          <template #default="{ row }">{{ row.reply || '—' }}</template>
        </el-table-column>
        <el-table-column prop="adjusted_score" label="核准调整" width="96" align="right">
          <template #default="{ row }">{{ scoreText(row.adjusted_score) }}</template>
        </el-table-column>
        <el-table-column label="提交时间" width="120">
          <template #default="{ row }">{{ dateTimeText(row.created_at) }}</template>
        </el-table-column>
        <el-table-column v-if="!isStudent" label="操作" width="92" fixed="right" align="center">
          <template #default="{ row }"><el-button v-if="row.status === 'pending'" link type="primary" @click="openHandle(row)">处理</el-button><span v-else class="muted">已处理</span></template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="appealDialog" title="提交公示申诉" width="min(560px, 94vw)" destroy-on-close>
      <el-alert title="申诉针对本轮公示成绩；提交后不能重复提交，处理结果可在下方查看。" type="info" :closable="false" show-icon class="mb-4" />
      <el-form label-width="96px">
        <el-form-item label="复核类别" required>
          <el-select v-model="appealForm.category" placeholder="选择需复核的类别" class="full-control">
            <el-option v-for="item in CATEGORY_OPTIONS" :key="item.value" v-bind="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="期望调整分">
          <el-input-number v-model="appealForm.expected_score" :min="0" :max="100" :precision="2" :step="0.5" />
          <span class="form-hint">仅作为复核参考，不代表最终加分</span>
        </el-form-item>
        <el-form-item label="申诉理由" required>
          <el-input v-model="appealForm.reason" type="textarea" :rows="5" minlength="5" maxlength="2000" show-word-limit placeholder="请说明具体项目、计算疑问、证明材料及希望复核的内容" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="appealDialog = false">取消</el-button>
        <el-button type="primary" @click="submitAppeal">提交申诉</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="handleDialog" title="处理申诉" width="min(580px, 94vw)" destroy-on-close>
      <el-descriptions v-if="handleRow" :column="2" border size="small" class="mb-4">
        <el-descriptions-item label="学生">{{ handleRow.student_name }}（{{ handleRow.student_id }}）</el-descriptions-item>
        <el-descriptions-item label="类别">{{ handleRow.category || '总分/其他' }}</el-descriptions-item>
        <el-descriptions-item label="理由" :span="2">{{ handleRow.reason }}</el-descriptions-item>
      </el-descriptions>
      <el-form label-width="104px">
        <el-form-item label="处理结果">
          <el-radio-group v-model="handleForm.status">
            <el-radio-button value="accepted">采纳</el-radio-button>
            <el-radio-button value="rejected">不采纳</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="handleForm.status === 'accepted'" label="核准加减分">
          <el-input-number v-model="handleForm.adjusted_score" :min="-100" :max="100" :precision="2" :step="0.5" />
          <span class="form-hint">正数加分、负数减分，按申诉类别计入；0 表示不调整</span>
        </el-form-item>
        <el-form-item v-if="handleForm.status === 'accepted'" label="处理后重算">
          <el-switch v-model="handleForm.recalculate" active-text="立即重算并更新排名" />
        </el-form-item>
        <el-form-item label="处理回复" required>
          <el-input v-model="handleForm.reply" type="textarea" :rows="4" minlength="2" maxlength="2000" show-word-limit placeholder="说明复核过程、核准依据或不采纳原因" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="handleDialog = false">取消</el-button>
        <el-button type="primary" :loading="handling" @click="submitHandle">确认处理</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="snapshotVisible" title="公示成绩快照" size="min(1080px, 96vw)" destroy-on-close>
      <p v-if="snapshotMeta" class="snapshot-subtitle">
        第 {{ snapshotMeta.round }} 轮 · {{ snapshotMeta.class_name || '全院' }} · {{ fullDateTimeText(snapshotMeta.start_at) }}
      </p>
      <el-table v-loading="snapshotLoading" :data="snapshotRows" border stripe size="small" max-height="calc(100vh - 170px)" empty-text="快照没有成绩记录">
        <el-table-column prop="ranking" label="排名" width="70" align="center" />
        <el-table-column prop="student_id" label="学号" width="126" fixed />
        <el-table-column prop="student_name" label="姓名" width="90" fixed />
        <el-table-column prop="class_name" label="班级" width="100" />
        <el-table-column prop="major" label="专业" min-width="110" show-overflow-tooltip />
        <el-table-column prop="total" label="总分" width="82" align="right"><template #default="{ row }">{{ scoreText(row.total) }}</template></el-table-column>
        <el-table-column prop="a_total" label="A" width="66" align="right"><template #default="{ row }">{{ scoreText(row.a_total) }}</template></el-table-column>
        <el-table-column prop="b" label="B" width="66" align="right"><template #default="{ row }">{{ scoreText(row.b) }}</template></el-table-column>
        <el-table-column prop="c_total" label="C" width="66" align="right"><template #default="{ row }">{{ scoreText(row.c_total) }}</template></el-table-column>
        <el-table-column prop="a1" label="A1" width="66" align="right"><template #default="{ row }">{{ scoreText(row.a1) }}</template></el-table-column>
        <el-table-column prop="a2" label="A2" width="66" align="right"><template #default="{ row }">{{ scoreText(row.a2) }}</template></el-table-column>
        <el-table-column prop="a3" label="A3" width="66" align="right"><template #default="{ row }">{{ scoreText(row.a3) }}</template></el-table-column>
        <el-table-column prop="c1" label="C1" width="66" align="right"><template #default="{ row }">{{ scoreText(row.c1) }}</template></el-table-column>
        <el-table-column prop="c2" label="C2" width="66" align="right"><template #default="{ row }">{{ scoreText(row.c2) }}</template></el-table-column>
        <el-table-column prop="c3" label="C3" width="66" align="right"><template #default="{ row }">{{ scoreText(row.c3) }}</template></el-table-column>
        <el-table-column prop="c4" label="C4" width="66" align="right"><template #default="{ row }">{{ scoreText(row.c4) }}</template></el-table-column>
      </el-table>
    </el-drawer>
  </div>
</template>

<style scoped>
.zc-page { max-width: var(--content-max-width); margin: 0 auto; padding: var(--page-padding); }
.page-heading { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 20px; }
.eyebrow { margin: 0 0 6px; color: var(--color-primary-600); font-size: 11px; font-weight: 700; letter-spacing: .12em; }
.page-heading h1 { margin: 0; font-size: 26px; }
.page-subtitle { margin: 8px 0 0; color: var(--text-secondary); font-size: 13px; }
.mb-4 { margin-bottom: 16px; }
.current-card, .start-card, .table-card { border: 1px solid var(--border-light); border-radius: var(--radius-xl); }
.current-card { display: flex; margin-bottom: 16px; background: var(--bg-secondary); }
.current-card.active { border-color: var(--color-primary-200); background: var(--color-primary-50); }
.current-card :deep(.el-card__body) { display: flex; align-items: center; justify-content: space-between; gap: 20px; width: 100%; }
.current-label { color: var(--text-tertiary); font-size: 11px; }
.current-copy h2 { margin: 5px 0 8px; font-size: 20px; }
.current-copy p { display: flex; align-items: center; gap: 10px; margin: 0 0 6px; color: var(--text-secondary); font-size: 12px; }
.current-copy small { color: var(--text-tertiary); font-size: 11px; }
.current-actions { display: flex; flex-direction: column; align-items: flex-end; gap: 8px; flex-shrink: 0; }
.start-card { margin-bottom: 16px; }
.start-card :deep(.el-card__body) { padding: 18px 20px 2px; }
.start-copy h2 { margin: 0 0 5px; font-size: 16px; }
.start-copy p { margin: 0 0 16px; color: var(--text-secondary); font-size: 12px; }
.year-select { width: 132px; } .semester-select { width: 120px; } .class-select { width: 160px; }
.table-card { margin-bottom: 16px; }
.card-title { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-weight: 600; }
.muted { color: var(--text-tertiary); font-size: 11px; font-weight: 400; }
.appeal-status { width: 130px; }
.time-separator { margin: 0 4px; color: var(--text-tertiary); }
.cell-sub { color: var(--text-tertiary); font-size: 11px; }
.full-control { width: 100%; }
.form-hint { margin-left: 12px; color: var(--text-tertiary); font-size: 12px; }
.snapshot-subtitle { margin: 0 0 14px; color: var(--text-secondary); font-size: 12px; }
@media (max-width: 900px) { .current-card :deep(.el-card__body) { flex-direction: column; align-items: flex-start; } .current-actions { align-items: flex-start; } }
@media (max-width: 768px) { .page-heading h1 { font-size: 22px; } .form-hint { display: block; margin: 6px 0 0; } }
</style>
