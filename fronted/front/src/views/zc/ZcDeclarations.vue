<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Refresh, Search } from '@element-plus/icons-vue'
import { useUserStore } from '@/store'
import { zcAPI } from '@/services/api'
import {
  DEFAULT_YEAR, YEAR_OPTIONS, SEMESTER_OPTIONS, CATEGORY_OPTIONS,
  DECLARATION_STATUS, asList, asData, cleanParams, errorText,
  scoreText, dateTimeText, formatParams
} from './zc-shared'

const userStore = useUserStore()
const isStudent = computed(() => userStore.userInfo.role === 'student')

const loading = ref(false)
const submitting = ref(false)
const reviewing = ref(false)
const loadError = ref('')
const rules = ref(null)
const declarations = ref([])
const totalLoaded = ref(0)
const currentPage = ref(1)
const pageSize = ref(50)

const filters = reactive({
  academic_year: DEFAULT_YEAR,
  semester: 'all',
  status: isStudent.value ? '' : 'pending',
  category: '',
  keyword: ''
})

const dialogVisible = ref(false)
const formRef = ref()
const form = reactive(emptyForm())

const reviewVisible = ref(false)
const reviewRow = ref(null)
const reviewForm = reactive({ status: 'approved', approved_score: 0, override_score: false, review_comment: '' })

function emptyForm() {
  return {
    academic_year: filters.academic_year,
    semester: filters.semester,
    category: 'A1',
    rule_code: '',
    item_name: '',
    params: { incremental: false },
    claimed_score: null,
    evidence: ''
  }
}

const ruleItems = computed(() => rules.value?.items || {})
const categoryRules = computed(() => Object.entries(ruleItems.value)
  .filter(([, rule]) => rule.cat === form.category)
  .map(([code, rule]) => ({ code, ...rule })))

const ruleOptions = computed(() => {
  const options = categoryRules.value.map(rule => ({ value: rule.code, label: `${rule.name}（${ruleLabel(rule)}）` }))
  if (form.category === 'C1') {
    options.unshift(
      { value: 'C1_COMPETITION', label: '科技竞赛（按类别/级别/奖项/作者排序）' },
      { value: 'C1_PAPER', label: '论文、专利或软著（按类型/作者排序）' },
      { value: 'C1_PROJECT', label: '创新创业项目（按级别/作者排序）' }
    )
  }
  options.push({ value: '__custom__', label: '其他项目（提交申报分，由教师核定）' })
  return options
})

const selectedRule = computed(() => ruleItems.value[form.rule_code] || null)
const isSpecialC1 = computed(() => ['C1_COMPETITION', 'C1_PAPER', 'C1_PROJECT'].includes(form.rule_code))
const canEditClaimed = computed(() => !selectedRule.value && !isSpecialC1.value)

const competitionLevels = computed(() => {
  const table = rules.value?.c1_competition?.[form.params.category || 'A'] || {}
  return Object.keys(table)
})
const competitionAwards = computed(() => {
  const table = rules.value?.c1_competition?.[form.params.category || 'A']?.[form.params.level] || {}
  return Object.keys(table)
})
const paperKinds = computed(() => Object.keys(rules.value?.c1_paper || {}))
const projectLevels = computed(() => Object.keys(rules.value?.c1_project || {}))
const awardOptions = computed(() => Object.keys(selectedRule.value?.awards || {}))

const authorRatio = (order) => {
  const ratios = rules.value?.author_ratio || [1, 0.6, 0.3, 0.1]
  return ratios[Math.min(Number(order || 1), ratios.length) - 1]
}

const referenceScore = computed(() => {
  const p = form.params || {}
  const rule = selectedRule.value
  if (rule) {
    if (rule.score !== undefined) return Number(rule.score)
    if (rule.range) return p.value === undefined || p.value === null || p.value === '' ? null : Number(p.value)
    if (rule.per !== undefined) return round(Number(rule.per) * Number(p.count || 0))
    if (rule.awards) return rule.awards[p.award] ?? null
    if (rule.rank_base !== undefined) {
      const rank = Number(p.rank || 1)
      return Math.max(Number(rule.participate || 0), Number(rule.rank_base) - (rank - 1) * Number(rule.rank_step))
    }
  }
  if (form.rule_code === 'C1_COMPETITION') {
    const base = rules.value?.c1_competition?.[p.category]?.[p.level]?.[p.award]
    // 与服务端一致：作者比例折算后四舍五入取整
    return base === undefined ? null : Math.floor(Number(base) * authorRatio(p.order) + 0.5)
  }
  if (form.rule_code === 'C1_PAPER') {
    const values = rules.value?.c1_paper?.[p.kind]
    if (!values) return null
    const order = Number(p.order || 1)
    if (order > 3) return Math.floor(Number(values[0]) * 0.1 + 0.5)
    return values[Math.max(order, 1) - 1]
  }
  if (form.rule_code === 'C1_PROJECT') {
    const base = rules.value?.c1_project?.[p.level]
    return base === undefined ? null : Math.floor(Number(base) * authorRatio(p.order) + 0.5)
  }
  return null
})

const reviewRule = computed(() => ruleItems.value[reviewRow.value?.rule_code] || null)
const reviewCanAdjust = computed(() => Boolean(reviewRow.value))
const isSpecialC1Review = computed(() => (
  ['C1_COMPETITION', 'C1_PAPER', 'C1_PROJECT'].includes(reviewRow.value?.rule_code)
))
const reviewNeedsOverride = computed(() => {
  const rule = reviewRule.value
  if (isSpecialC1Review.value) return true
  return Boolean(rule && !rule.range)
})

const reviewRange = computed(() => reviewRule.value?.range || null)

const filteredDeclarations = computed(() => {
  const keyword = filters.keyword.trim().toLowerCase()
  if (!keyword) return declarations.value
  return declarations.value.filter(item => [item.student_name, item.student_id, item.item_name, item.class_name]
    .some(value => String(value || '').toLowerCase().includes(keyword)))
})

const pagedDeclarations = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value
  return filteredDeclarations.value.slice(start, start + pageSize.value)
})

function round(value) {
  return Math.round((Number(value) + Number.EPSILON) * 10000) / 10000
}

function ruleLabel(rule) {
  if (rule.score !== undefined) return `${rule.score} 分`
  if (rule.per !== undefined) return `${rule.per} 分/次`
  if (rule.range) return `${rule.range[0]}-${rule.range[1]} 分`
  if (rule.awards) return '按奖项'
  if (rule.rank_base !== undefined) return '按名次'
  return '教师核定'
}

function defaultParams(code) {
  const rule = ruleItems.value[code]
  if (!rule) {
    if (code === 'C1_COMPETITION') {
      const category = 'A'
      const level = Object.keys(rules.value?.c1_competition?.[category] || {})[0]
      const award = Object.keys(rules.value?.c1_competition?.[category]?.[level] || {})[0]
      return { category, level, award, order: 1 }
    }
    if (code === 'C1_PAPER') return { kind: paperKinds.value[0], order: 1 }
    if (code === 'C1_PROJECT') return { level: projectLevels.value[0], order: 1 }
    return {}
  }
  if (rule.range) return { value: rule.range[0] }
  if (rule.per !== undefined) return { count: 1 }
  if (rule.awards) return { award: Object.keys(rule.awards)[0] }
  if (rule.rank_base !== undefined) return { rank: 1 }
  return {}
}

function syncRule({ keepName = false } = {}) {
  form.params = { incremental: false, ...defaultParams(form.rule_code) }
  const rule = selectedRule.value
  const specialNames = {
    C1_COMPETITION: '科技类竞赛',
    C1_PAPER: '论文、专利或软著',
    C1_PROJECT: '创新创业项目'
  }
  if (!keepName) form.item_name = rule?.name || specialNames[form.rule_code] || ''
  form.claimed_score = referenceScore.value
}

function changeCategory() {
  const first = form.category === 'C1' ? 'C1_COMPETITION' : (categoryRules.value[0]?.code || '__custom__')
  form.rule_code = first
  syncRule()
}

function updateReference() {
  const score = referenceScore.value
  if (score !== null) form.claimed_score = score
  if (selectedRule.value?.range) form.params.value = form.claimed_score
}

function changeCompetitionCategory() {
  const table = rules.value?.c1_competition?.[form.params.category] || {}
  form.params.level = Object.keys(table)[0]
  form.params.award = Object.keys(table[form.params.level] || {})[0]
  updateReference()
}

async function loadRules() {
  try {
    rules.value = asData(await zcAPI.getRules())
    if (!form.rule_code && ruleOptions.value.length) {
      form.rule_code = ruleOptions.value[0].value
      syncRule()
    }
  } catch (error) {
    loadError.value = errorText(error, '细则加载失败，仍可提交其他项目由教师核定')
    rules.value = null
  }
}

async function loadDeclarations() {
  loading.value = true
  loadError.value = ''
  try {
    const data = await zcAPI.getDeclarations(cleanParams({
      academic_year: filters.academic_year,
      semester: filters.semester,
      status: filters.status,
      category: filters.category,
      limit: 5000
    }))
    declarations.value = asList(data)
    totalLoaded.value = declarations.value.length
    currentPage.value = 1
  } catch (error) {
    loadError.value = errorText(error, '申报列表加载失败')
    declarations.value = []
  } finally {
    loading.value = false
  }
}

function search() { loadDeclarations() }

function openCreate() {
  Object.assign(form, emptyForm())
  form.academic_year = filters.academic_year
  form.semester = filters.semester
  form.category = 'A1'
  dialogVisible.value = true
  if (!rules.value) loadRules().then(() => syncRule())
  else {
    form.rule_code = categoryRules.value[0]?.code || '__custom__'
    syncRule()
  }
}

async function submitDeclaration() {
  if (!form.item_name || form.item_name.trim().length < 2) {
    ElMessage.warning('请填写至少 2 个字的项目名称')
    return
  }
  if (selectedRule.value?.range) {
    const [min, max] = selectedRule.value.range
    const value = Number(form.params.value)
    if (!Number.isFinite(value) || value < min || value > max) {
      ElMessage.warning(`${selectedRule.value.name} 的分值须在 ${min}–${max} 之间`)
      return
    }
  }
  if (form.claimed_score === null || form.claimed_score === '' || Number(form.claimed_score) < 0) {
    ElMessage.warning('请填写有效的非负申报分值')
    return
  }
  submitting.value = true
  try {
    await zcAPI.createDeclaration({
      academic_year: form.academic_year,
      semester: form.semester,
      category: form.category,
      rule_code: form.rule_code === '__custom__' || !form.rule_code ? null : form.rule_code,
      item_name: form.item_name.trim(),
      params: cleanParams(form.params),
      claimed_score: Number(form.claimed_score),
      evidence: form.evidence?.trim() || null
    })
    ElMessage.success('申报已提交，等待审核')
    dialogVisible.value = false
    filters.status = ''
    await loadDeclarations()
  } catch (error) {
    ElMessage.error(errorText(error, '申报提交失败'))
  } finally {
    submitting.value = false
  }
}

async function cancelDeclaration(row) {
  try {
    await ElMessageBox.confirm(`确定撤销“${row.item_name}”吗？仅待审核申报可撤销。`, '撤销申报', {
      type: 'warning', confirmButtonText: '确认撤销', cancelButtonText: '保留'
    })
    await zcAPI.cancelDeclaration(row.id)
    ElMessage.success('申报已撤销')
    await loadDeclarations()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(errorText(error, '撤销失败'))
  }
}

function openReview(row, status = 'approved') {
  reviewRow.value = row
  reviewForm.status = status
  reviewForm.approved_score = row.claimed_score ?? 0
  reviewForm.override_score = false
  reviewForm.review_comment = ''
  reviewVisible.value = true
}

async function submitReview() {
  if (reviewForm.status === 'rejected' && !reviewForm.review_comment.trim()) {
    ElMessage.warning('驳回时请填写审核意见，便于学生补充材料')
    return
  }
  if (reviewForm.status === 'approved' && reviewCanAdjust.value &&
    (reviewForm.approved_score === null || Number(reviewForm.approved_score) < 0)) {
    ElMessage.warning('核准分不能为负数')
    return
  }
  if (reviewForm.status === 'approved' && reviewRange.value) {
    const [min, max] = reviewRange.value
    if (Number(reviewForm.approved_score) < min || Number(reviewForm.approved_score) > max) {
      ElMessage.warning(`核准分须在 ${min}–${max} 区间内`)
      return
    }
  }
  reviewing.value = true
  try {
    const payload = {
      status: reviewForm.status,
      review_comment: reviewForm.review_comment.trim() || null
    }
    if (reviewForm.status === 'approved' && reviewCanAdjust.value) {
      payload.approved_score = Number(reviewForm.approved_score)
      payload.override_score = reviewForm.override_score
    }
    await zcAPI.reviewDeclaration(reviewRow.value.id, payload)
    ElMessage.success(reviewForm.status === 'approved' ? '已通过审核' : '已驳回申报')
    reviewVisible.value = false
    await loadDeclarations()
  } catch (error) {
    ElMessage.error(errorText(error, '审核失败'))
  } finally {
    reviewing.value = false
  }
}

const statusMeta = (status) => DECLARATION_STATUS[status] || { label: status || '—', type: 'info' }

onMounted(async () => {
  await loadRules()
  await loadDeclarations()
})
</script>

<template>
  <div class="zc-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">DECLARATION & REVIEW</p>
        <h1>{{ isStudent ? '项目申报' : '申报审核' }}</h1>
        <p class="page-subtitle">
          {{ isStudent ? '按综测细则提交 A1/A2/A3 与 C1–C4 项目，可撤销待审核记录。' : '核对学生申报参数与佐证，通过、驳回或调整可核定项目的分数。' }}
        </p>
      </div>
      <el-button v-if="isStudent" type="primary" :icon="Plus" @click="openCreate">新增申报</el-button>
    </header>

    <el-alert v-if="loadError" :title="loadError" type="error" show-icon :closable="false" class="mb-4">
      <el-button text type="primary" @click="loadDeclarations">重试列表</el-button>
    </el-alert>

    <el-card shadow="never" class="filter-card">
      <el-form inline @submit.prevent="search">
        <el-form-item label="学年">
          <el-select v-model="filters.academic_year" filterable allow-create class="year-select">
            <el-option v-for="year in YEAR_OPTIONS" :key="year" :label="year" :value="year" />
          </el-select>
        </el-form-item>
        <el-form-item label="学期">
          <el-select v-model="filters.semester" class="semester-select">
            <el-option v-for="item in SEMESTER_OPTIONS" :key="item.value" v-bind="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="类别">
          <el-select v-model="filters.category" clearable placeholder="全部类别" class="category-select">
            <el-option v-for="item in CATEGORY_OPTIONS" :key="item.value" v-bind="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="filters.status" clearable placeholder="全部状态" class="status-select">
            <el-option v-for="(item, value) in DECLARATION_STATUS" :key="value" :label="item.label" :value="value" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="!isStudent" label="检索">
          <el-input v-model="filters.keyword" clearable placeholder="姓名/学号/项目/班级" class="keyword-input" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :icon="Search" @click="search">查询</el-button>
          <el-button :icon="Refresh" @click="loadDeclarations">刷新</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card shadow="never" class="table-card">
      <template #header>
        <div class="card-title"><span>{{ isStudent ? '我的申报记录' : '申报列表' }}</span><span class="muted">当前加载 {{ totalLoaded }} 条；教师端可在结果内检索</span></div>
      </template>
      <el-table v-loading="loading" :data="pagedDeclarations" border stripe empty-text="没有符合条件的申报">
        <el-table-column v-if="!isStudent" prop="student_name" label="学生" width="100" fixed>
          <template #default="{ row }">
            <strong>{{ row.student_name || '—' }}</strong>
            <div class="cell-sub">{{ row.student_id }}</div>
          </template>
        </el-table-column>
        <el-table-column v-if="!isStudent" prop="class_name" label="班级" width="100" />
        <el-table-column prop="category" label="类别" width="74" align="center">
          <template #default="{ row }"><el-tag effect="plain">{{ row.category }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="item_name" label="项目" min-width="190" show-overflow-tooltip />
        <el-table-column label="申报参数" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ formatParams(row.params) }}</template>
        </el-table-column>
        <el-table-column prop="claimed_score" label="申报分" width="82" align="right">
          <template #default="{ row }">{{ scoreText(row.claimed_score) }}</template>
        </el-table-column>
        <el-table-column prop="approved_score" label="核准分" width="82" align="right">
          <template #default="{ row }"><strong class="approved-score">{{ scoreText(row.approved_score) }}</strong></template>
        </el-table-column>
        <el-table-column label="状态" width="112" align="center">
          <template #default="{ row }"><el-tag :type="statusMeta(row.status).type" size="small">{{ statusMeta(row.status).label }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="evidence" label="佐证说明" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ row.evidence || '—' }}</template>
        </el-table-column>
        <el-table-column label="提交时间" width="116">
          <template #default="{ row }">{{ dateTimeText(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="审核意见" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ row.review_comment || '—' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="142" fixed="right" align="center">
          <template #default="{ row }">
            <template v-if="row.status === 'pending'">
              <el-button v-if="isStudent" link type="danger" @click="cancelDeclaration(row)">撤销</el-button>
              <template v-else>
                <el-button link type="success" @click="openReview(row, 'approved')">通过</el-button>
                <el-button link type="danger" @click="openReview(row, 'rejected')">驳回</el-button>
              </template>
            </template>
            <span v-else class="muted">已处理</span>
          </template>
        </el-table-column>
      </el-table>
      <div class="pager">
        <el-pagination
          v-model:current-page="currentPage"
          :page-size="pageSize"
          :total="filteredDeclarations.length"
          layout="total, prev, pager, next"
          background
          small
        />
      </div>
    </el-card>

    <el-dialog v-model="dialogVisible" title="提交综测项目申报" width="min(680px, 94vw)" destroy-on-close>
      <el-alert title="审核通过后才计入计算；同类取最高、累计项封顶等规则由后端统一执行。" type="info" :closable="false" show-icon class="mb-4" />
      <el-form ref="formRef" :model="form" label-width="96px">
        <el-row :gutter="14">
          <el-col :sm="12">
            <el-form-item label="学年" required>
              <el-select v-model="form.academic_year" filterable allow-create class="full-control">
                <el-option v-for="year in YEAR_OPTIONS" :key="year" :label="year" :value="year" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :sm="12">
            <el-form-item label="学期" required>
              <el-select v-model="form.semester" class="full-control">
                <el-option v-for="item in SEMESTER_OPTIONS" :key="item.value" v-bind="item" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="项目类别" required>
          <el-radio-group v-model="form.category" @change="changeCategory">
            <el-radio-button v-for="item in CATEGORY_OPTIONS" :key="item.value" :value="item.value">{{ item.value }}</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="细则项目" required>
          <el-select v-model="form.rule_code" filterable class="full-control" :loading="!rules" @change="syncRule()">
            <el-option v-for="item in ruleOptions" :key="item.value" v-bind="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="项目名称" required>
          <el-input v-model="form.item_name" maxlength="255" show-word-limit placeholder="例如：校级一等奖学金 / 省赛二等奖" />
        </el-form-item>

        <el-form-item v-if="selectedRule?.per !== undefined" label="次数/数量">
          <el-input-number v-model="form.params.count" :min="0" :step="1" step-strictly @change="updateReference" />
          <span class="form-hint">每次 {{ selectedRule.per }} 分</span>
        </el-form-item>
        <el-form-item v-if="selectedRule?.range" label="申报分值" required>
          <el-input-number v-model="form.params.value" :min="selectedRule.range[0]" :max="selectedRule.range[1]" :step="0.5" @change="updateReference" />
          <span class="form-hint">允许区间 {{ selectedRule.range[0] }}–{{ selectedRule.range[1] }} 分</span>
        </el-form-item>
        <el-form-item v-if="selectedRule?.awards" label="获奖等级" required>
          <el-select v-model="form.params.award" @change="updateReference">
            <el-option v-for="award in awardOptions" :key="award" :label="award" :value="award" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="selectedRule?.rank_base !== undefined" label="比赛名次">
          <el-input-number v-model="form.params.rank" :min="1" :step="1" step-strictly @change="updateReference" />
        </el-form-item>

        <template v-if="form.rule_code === 'C1_COMPETITION'">
          <el-form-item label="竞赛类别">
            <el-radio-group v-model="form.params.category" @change="changeCompetitionCategory">
              <el-radio-button value="A">A 类</el-radio-button>
              <el-radio-button value="B">B 类</el-radio-button>
            </el-radio-group>
          </el-form-item>
          <el-form-item label="竞赛级别">
            <el-select v-model="form.params.level" @change="form.params.award = competitionAwards[0]; updateReference()">
              <el-option v-for="level in competitionLevels" :key="level" :label="level" :value="level" />
            </el-select>
          </el-form-item>
          <el-form-item label="竞赛奖项">
            <el-select v-model="form.params.award" @change="updateReference">
              <el-option v-for="award in competitionAwards" :key="award" :label="award" :value="award" />
            </el-select>
          </el-form-item>
        </template>
        <el-form-item v-if="form.rule_code === 'C1_PAPER'" label="成果类型">
          <el-select v-model="form.params.kind" @change="updateReference">
            <el-option v-for="kind in paperKinds" :key="kind" :label="kind" :value="kind" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="form.rule_code === 'C1_PROJECT'" label="项目级别">
          <el-select v-model="form.params.level" @change="updateReference">
            <el-option v-for="level in projectLevels" :key="level" :label="level" :value="level" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="isSpecialC1 || selectedRule" label="作者排序">
          <el-input-number v-if="isSpecialC1" v-model="form.params.order" :min="1" :max="20" :step="1" step-strictly @change="updateReference" />
          <span v-else class="form-hint">固定分、次数、奖项和名次按所选细则自动核算。</span>
        </el-form-item>

        <el-form-item label="申报分值" required>
          <el-input-number
            v-model="form.claimed_score"
            :min="0"
            :precision="2"
            :step="0.5"
            :disabled="Boolean(selectedRule || isSpecialC1)"
          />
          <span v-if="referenceScore !== null" class="form-hint">按所选规则参数测算为 {{ scoreText(referenceScore) }} 分，审核时以相同参数核算</span>
          <span v-else-if="!canEditClaimed" class="form-hint">请先完整选择规则参数；无细则编码时可自主填写申报分</span>
        </el-form-item>
        <el-form-item label="导入后新增">
          <el-switch v-model="form.params.incremental" />
          <span class="form-hint">若该类别已有导入总分，仅开启此项的新增项目会追加；未开启可避免与公示表重复计分。</span>
        </el-form-item>
        <el-form-item label="佐证说明">
          <el-input v-model="form.evidence" type="textarea" :rows="3" maxlength="2000" show-word-limit placeholder="填写证书编号、颁发单位、材料存放位置等；证书原件可在“材料上传”中留存。" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitDeclaration">提交申报</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="reviewVisible" title="审核项目申报" width="min(560px, 94vw)" destroy-on-close>
      <el-descriptions v-if="reviewRow" :column="2" border size="small" class="mb-4">
        <el-descriptions-item label="学生">{{ reviewRow.student_name }}（{{ reviewRow.student_id }}）</el-descriptions-item>
        <el-descriptions-item label="类别">{{ reviewRow.category }}</el-descriptions-item>
        <el-descriptions-item label="项目" :span="2">{{ reviewRow.item_name }}</el-descriptions-item>
        <el-descriptions-item label="参数" :span="2">{{ formatParams(reviewRow.params) }}</el-descriptions-item>
        <el-descriptions-item label="申报分">{{ scoreText(reviewRow.claimed_score) }}</el-descriptions-item>
        <el-descriptions-item label="佐证">{{ reviewRow.evidence || '—' }}</el-descriptions-item>
      </el-descriptions>
      <el-form label-width="92px">
        <el-form-item label="审核结果">
          <el-radio-group v-model="reviewForm.status">
            <el-radio-button value="approved">通过</el-radio-button>
            <el-radio-button value="rejected">驳回</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="reviewForm.status === 'approved' && reviewCanAdjust" label="核准分数" required>
          <el-input-number
            v-model="reviewForm.approved_score"
            :min="reviewRange?.[0] ?? 0"
            :max="reviewRange?.[1]"
            :precision="2"
            :step="0.5"
          />
          <span class="form-hint">
            {{ reviewRange ? `允许 ${reviewRange[0]}–${reviewRange[1]} 分` : '无细则编码的自主申报按核准分计入；固定规则默认按参数自动核算。' }}
          </span>
        </el-form-item>
        <el-form-item v-if="reviewForm.status === 'approved' && reviewNeedsOverride" label="手动覆盖">
          <el-switch v-model="reviewForm.override_score" />
          <span class="form-hint">关闭时按规则参数自动计分；确需按材料核定时开启，再填写上方核准分。</span>
        </el-form-item>
        <el-form-item label="审核意见" :required="reviewForm.status === 'rejected'">
          <el-input v-model="reviewForm.review_comment" type="textarea" :rows="3" maxlength="1000" show-word-limit placeholder="通过意见可选填；驳回时请说明需补充或修正的内容" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="reviewVisible = false">取消</el-button>
        <el-button :type="reviewForm.status === 'approved' ? 'success' : 'danger'" :loading="reviewing" @click="submitReview">确认{{ reviewForm.status === 'approved' ? '通过' : '驳回' }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.zc-page { max-width: var(--content-max-width); margin: 0 auto; padding: var(--page-padding); }
.page-heading { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 20px; }
.eyebrow { margin: 0 0 6px; color: var(--color-primary-600); font-size: 11px; font-weight: 700; letter-spacing: .12em; }
.page-heading h1 { margin: 0; font-size: 26px; }
.page-subtitle { margin: 8px 0 0; color: var(--text-secondary); font-size: 13px; }
.mb-4 { margin-bottom: 16px; }
.filter-card, .table-card { border: 1px solid var(--border-light); border-radius: var(--radius-xl); }
.filter-card { margin-bottom: 16px; }
.filter-card :deep(.el-card__body) { padding: 18px 20px 4px; }
.year-select { width: 132px; } .semester-select { width: 120px; } .category-select { width: 140px; } .status-select { width: 140px; } .keyword-input { width: 210px; }
.card-title { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-weight: 600; }
.muted { color: var(--text-tertiary); font-size: 11px; font-weight: 400; }
.cell-sub { color: var(--text-tertiary); font-size: 11px; font-weight: 400; }
.approved-score { color: var(--color-success-700); }
.full-control { width: 100%; }
.form-hint { margin-left: 12px; color: var(--text-tertiary); font-size: 12px; line-height: 1.5; }
.review-tip { margin-bottom: 16px; }
.pager { display: flex; justify-content: flex-end; margin-top: 14px; }
@media (max-width: 768px) { .page-heading h1 { font-size: 22px; } .keyword-input { width: 160px; } .form-hint { display: block; margin: 6px 0 0; } }
</style>
