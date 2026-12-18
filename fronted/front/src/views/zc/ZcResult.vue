<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Download, Refresh, Search } from '@element-plus/icons-vue'
import { useUserStore } from '@/store'
import { zcAPI, zcDownloadFilename, saveBlobDownload } from '@/services/api'
import {
  DEFAULT_YEAR, YEAR_OPTIONS, SEMESTER_OPTIONS, asList, asData, cleanParams,
  errorText, scoreText, dateTimeText, DECLARATION_STATUS, APPEAL_STATUS
} from './zc-shared'

const router = useRouter()
const userStore = useUserStore()
const isStudent = computed(() => userStore.userInfo.role === 'student')

const loading = ref(false)
const exporting = ref(false)
const calculating = ref(false)
const loadError = ref('')
const results = ref([])
const overview = ref(null)
const meta = ref({ classes: [], majors: [] })
const rules = ref(null)
const detailVisible = ref(false)
const detailRow = ref(null)
const calcSummary = ref(null)

const filters = reactive({
  academic_year: DEFAULT_YEAR,
  semester: 'all',
  class_name: '',
  major: ''
})
const calculateForm = reactive({ b_mode: 'auto', rank_scope: 'major' })

const currentResult = computed(() => overview.value?.result || null)
const student = computed(() => overview.value?.student || {})
const declarations = computed(() => overview.value?.declarations || [])
const appeals = computed(() => overview.value?.appeals || [])

const rowsWithClassRank = computed(() => {
  const groups = new Map()
  results.value.forEach(row => {
    const key = row.class_name || '未分班'
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key).push(row)
  })
  const rankMap = new Map()
  groups.forEach(rows => {
    const sorted = [...rows].sort((a, b) => {
      const totalDiff = Number(b.total || 0) - Number(a.total || 0)
      return totalDiff || Number(b.b || 0) - Number(a.b || 0)
    })
    let previousKey = null
    let previousRank = 0
    sorted.forEach((row, index) => {
      const key = `${Number(row.total || 0).toFixed(4)}|${Number(row.b || 0).toFixed(4)}`
      const rank = key === previousKey ? previousRank : index + 1
      rankMap.set(row.id || row.student_id, rank)
      previousKey = key
      previousRank = rank
    })
  })
  return results.value.map(row => ({ ...row, class_ranking: rankMap.get(row.id || row.student_id) }))
})

const averageTotal = computed(() => {
  if (!results.value.length) return '—'
  return scoreText(results.value.reduce((sum, row) => sum + Number(row.total || 0), 0) / results.value.length)
})
const highestTotal = computed(() => {
  if (!results.value.length) return '—'
  return scoreText(Math.max(...results.value.map(row => Number(row.total || 0))))
})

const baseParams = () => cleanParams({
  academic_year: filters.academic_year,
  semester: filters.semester,
  class_name: filters.class_name,
  major: filters.major
})

const loadMeta = async () => {
  try {
    meta.value = asData(await zcAPI.getMeta(filters.academic_year)) || { classes: [], majors: [] }
  } catch {
    // 筛选项加载失败不阻塞结果列表，接口错误已由拦截器提示。
  }
}

const loadRules = async () => {
  try {
    rules.value = asData(await zcAPI.getRules())
  } catch {
    rules.value = null
  }
}

const loadData = async () => {
  loading.value = true
  loadError.value = ''
  try {
    if (isStudent.value) {
      overview.value = asData(await zcAPI.getMyOverview({
        academic_year: filters.academic_year,
        semester: filters.semester
      }))
      results.value = currentResult.value ? [currentResult.value] : []
      const savedScope = currentResult.value?.rank_scope
      if (savedScope) calculateForm.rank_scope = savedScope
    } else {
      const data = await zcAPI.getResults({ ...baseParams(), limit: 2000 })
      results.value = asList(data)
      const savedScope = results.value.find(row => row.rank_scope)?.rank_scope
      if (savedScope) calculateForm.rank_scope = savedScope
    }
  } catch (error) {
    loadError.value = errorText(error, '综测结果加载失败')
    results.value = []
    overview.value = null
  } finally {
    loading.value = false
  }
}

const search = () => {
  if (isStudent.value) loadData()
  else loadData()
}

const calculate = async () => {
  calculating.value = true
  try {
    const data = asData(await zcAPI.calculate({
      academic_year: filters.academic_year,
      semester: filters.semester,
      class_name: filters.class_name || null,
      major: filters.major || null,
      b_mode: calculateForm.b_mode,
      rank_scope: calculateForm.rank_scope
    }))
    calcSummary.value = data
    ElMessage.success(`计算完成：${data?.calculated ?? 0} 人参与排名`)
    await loadData()
  } catch (error) {
    ElMessage.error(errorText(error, '计算失败'))
  } finally {
    calculating.value = false
  }
}

const exportExcel = async () => {
  exporting.value = true
  try {
    const response = await zcAPI.exportResults(baseParams())
    const blob = response.data
    if (!(blob instanceof Blob)) throw new Error('导出响应不是文件流')
    const filename = zcDownloadFilename(response.headers, `综测结果_${filters.academic_year}_${filters.semester}.xlsx`)
    saveBlobDownload(blob, filename)
    ElMessage.success('导出已开始')
  } catch (error) {
    ElMessage.error(errorText(error, '导出失败'))
  } finally {
    exporting.value = false
  }
}

const openDetail = (row) => {
  if (!row) return
  detailRow.value = row
  detailVisible.value = true
}

const statusMeta = (map, status) => map[status] || { label: status || '—', type: 'info' }

onMounted(() => {
  loadMeta()
  loadRules()
  loadData()
})
</script>

<template>
  <div class="zc-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">COMPREHENSIVE EVALUATION</p>
        <h1>{{ isStudent ? '我的综测' : '综测工作台' }}</h1>
        <p class="page-subtitle">
          {{ isStudent ? '查看本人加权总分、分项成绩、排名与申报申诉进度。' : '按学年、班级和专业核算成绩，核对排名并导出综合测评表。' }}
        </p>
      </div>
      <div v-if="isStudent" class="heading-actions">
        <el-select v-model="filters.academic_year" class="year-select" @change="loadData">
          <el-option v-for="year in YEAR_OPTIONS" :key="year" :label="year" :value="year" />
        </el-select>
        <el-select v-model="filters.semester" class="semester-select" @change="loadData">
          <el-option v-for="item in SEMESTER_OPTIONS" :key="item.value" v-bind="item" />
        </el-select>
      </div>
      <el-button v-else :icon="Download" :loading="exporting" @click="exportExcel">
        导出 Excel
      </el-button>
    </header>

    <el-alert v-if="loadError" :title="loadError" type="error" show-icon :closable="false" class="mb-4">
      <el-button text type="primary" @click="loadData">重新加载</el-button>
    </el-alert>

    <template v-if="isStudent">
      <section v-loading="loading" class="score-hero">
        <div class="score-main">
          <span class="score-label">综合测评总成绩 M</span>
          <strong>{{ scoreText(currentResult?.total) }}</strong>
          <span class="score-unit">分</span>
          <p>{{ student.name || userStore.userInfo.name }} · {{ student.class_name || currentResult?.class_name || '班级信息待同步' }}</p>
        </div>
        <div class="score-rank">
          <span>专业排名</span>
          <strong>{{ currentResult?.ranking ?? '—' }}</strong>
          <small>按总分、学业成绩依次排序，同分并列</small>
        </div>
        <div class="score-formula">
          <span>A × 20%</span><span>B × 70%</span><span>C × 10%</span>
          <p>{{ rules?.formula || 'A 为思想道德素质，B 为学习成绩，C 为素质拓展。' }}</p>
        </div>
      </section>

      <el-row :gutter="16" class="metric-row">
        <el-col :xs="12" :md="6"><div class="metric-card"><span>A 思想道德</span><strong>{{ scoreText(currentResult?.a_total) }}</strong><small>加权 {{ scoreText(currentResult?.a_weighted) }}</small></div></el-col>
        <el-col :xs="12" :md="6"><div class="metric-card"><span>B 学习成绩</span><strong>{{ scoreText(currentResult?.b) }}</strong><small>加权 {{ scoreText(currentResult?.b_weighted) }}</small></div></el-col>
        <el-col :xs="12" :md="6"><div class="metric-card"><span>C 素质拓展</span><strong>{{ scoreText(currentResult?.c_total) }}</strong><small>加权 {{ scoreText(currentResult?.c_weighted) }}</small></div></el-col>
        <el-col :xs="12" :md="6"><div class="metric-card"><span>更新时间</span><strong class="metric-time">{{ dateTimeText(currentResult?.updated_at) }}</strong><small>{{ currentResult?.status || '暂无计算记录' }}</small></div></el-col>
      </el-row>

      <el-row :gutter="16" class="content-grid">
        <el-col :lg="14">
          <el-card shadow="never" class="zc-card">
            <template #header><div class="card-title"><span>分项明细</span><el-button text type="primary" @click="openDetail(currentResult)" :disabled="!currentResult">计算说明</el-button></div></template>
            <el-descriptions :column="2" border size="small">
              <el-descriptions-item label="A1 基础分">{{ scoreText(currentResult?.a1) }}</el-descriptions-item>
              <el-descriptions-item label="A2 附加分">{{ scoreText(currentResult?.a2) }}</el-descriptions-item>
              <el-descriptions-item label="A3 扣罚分">{{ scoreText(currentResult?.a3) }}</el-descriptions-item>
              <el-descriptions-item label="B 学习成绩">{{ scoreText(currentResult?.b) }}</el-descriptions-item>
              <el-descriptions-item label="C1 科技竞赛">{{ scoreText(currentResult?.c1) }}</el-descriptions-item>
              <el-descriptions-item label="C2 体育竞技">{{ scoreText(currentResult?.c2) }}</el-descriptions-item>
              <el-descriptions-item label="C3 文化艺术">{{ scoreText(currentResult?.c3) }}</el-descriptions-item>
              <el-descriptions-item label="C4 创新创业">{{ scoreText(currentResult?.c4) }}</el-descriptions-item>
            </el-descriptions>
            <el-empty v-if="!currentResult && !loading" description="本学年学期还没有综测结果，请先完成学业成绩导入与计算" :image-size="76" />
          </el-card>
        </el-col>
        <el-col :lg="10">
          <el-card shadow="never" class="zc-card status-card">
            <template #header><div class="card-title"><span>我的事项</span><el-button text type="primary" @click="router.push('/sb')">项目申报</el-button></div></template>
            <div class="status-summary">
              <div><strong>{{ declarations.filter(d => d.status === 'pending').length }}</strong><span>待审核申报</span></div>
              <div><strong>{{ appeals.filter(a => a.status === 'pending').length }}</strong><span>待处理申诉</span></div>
            </div>
            <el-timeline v-if="declarations.length || appeals.length">
              <el-timeline-item v-for="item in declarations.slice(0, 4)" :key="`d-${item.id}`" :timestamp="dateTimeText(item.created_at)">
                申报 {{ item.item_name }}
                <el-tag size="small" :type="statusMeta(DECLARATION_STATUS, item.status).type">{{ statusMeta(DECLARATION_STATUS, item.status).label }}</el-tag>
              </el-timeline-item>
              <el-timeline-item v-for="item in appeals.slice(0, 3)" :key="`a-${item.id}`" :timestamp="dateTimeText(item.created_at)">
                申诉：{{ item.reason }}
                <el-tag size="small" :type="statusMeta(APPEAL_STATUS, item.status).type">{{ statusMeta(APPEAL_STATUS, item.status).label }}</el-tag>
              </el-timeline-item>
            </el-timeline>
            <el-empty v-else description="暂无申报或申诉记录" :image-size="64" />
            <el-button class="full-btn" @click="router.push('/gs')">查看公示与申诉</el-button>
          </el-card>
        </el-col>
      </el-row>
    </template>

    <template v-else>
      <el-card shadow="never" class="filter-card">
        <el-form inline @submit.prevent="search">
          <el-form-item label="学年">
            <el-select v-model="filters.academic_year" class="year-select" filterable allow-create @change="loadMeta">
              <el-option v-for="year in YEAR_OPTIONS" :key="year" :label="year" :value="year" />
            </el-select>
          </el-form-item>
          <el-form-item label="学期">
            <el-select v-model="filters.semester" class="semester-select">
              <el-option v-for="item in SEMESTER_OPTIONS" :key="item.value" v-bind="item" />
            </el-select>
          </el-form-item>
          <el-form-item label="班级">
            <el-select v-model="filters.class_name" clearable filterable placeholder="全部班级" class="filter-select">
              <el-option v-for="item in meta.classes" :key="item" :label="item" :value="item" />
            </el-select>
          </el-form-item>
          <el-form-item label="专业">
            <el-select v-model="filters.major" clearable filterable placeholder="全部专业" class="filter-select">
              <el-option v-for="item in meta.majors" :key="item" :label="item" :value="item" />
            </el-select>
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :icon="Search" @click="search">查询</el-button>
            <el-button :icon="Refresh" @click="loadData">刷新</el-button>
          </el-form-item>
        </el-form>
        <div class="calculate-bar">
          <div class="calculate-copy">
            <strong>重新计算与排名</strong>
            <span>范围沿用当前班级/专业筛选；不选则计算本学年有成绩或综测记录的学生。</span>
          </div>
          <el-select v-model="calculateForm.b_mode" class="b-mode-select" aria-label="B 成绩来源">
            <el-option label="自动：学业成绩优先" value="auto" />
            <el-option label="仅学业成绩" value="academic" />
            <el-option label="使用公示原值" value="published" />
          </el-select>
          <el-select v-model="calculateForm.rank_scope" class="rank-scope-select" aria-label="排名范围">
            <el-option label="按专业排名" value="major" />
            <el-option label="按班级排名" value="class" />
          </el-select>
          <el-button type="primary" plain :loading="calculating" @click="calculate">开始计算</el-button>
        </div>
      </el-card>

      <el-row :gutter="16" class="metric-row">
        <el-col :xs="12" :md="6"><div class="metric-card"><span>当前结果</span><strong>{{ results.length }}</strong><small>条已计算记录</small></div></el-col>
        <el-col :xs="12" :md="6"><div class="metric-card"><span>平均分</span><strong>{{ averageTotal }}</strong><small>当前筛选范围</small></div></el-col>
        <el-col :xs="12" :md="6"><div class="metric-card"><span>最高分</span><strong>{{ highestTotal }}</strong><small>综合测评总分</small></div></el-col>
        <el-col :xs="12" :md="6"><div class="metric-card"><span>最近计算跳过</span><strong>{{ calcSummary?.skipped?.length ?? '—' }}</strong><small>{{ calcSummary?.alerts_generated ?? '尚未执行本次计算' }} 条告警</small></div></el-col>
      </el-row>

      <el-card shadow="never" class="table-card">
        <template #header><div class="card-title"><span>成绩与排名</span><span class="muted">后端排名范围：{{ calculateForm.rank_scope === 'major' ? '专业' : '班级' }}；另附按班内数据折算的名次</span></div></template>
        <el-table v-loading="loading" :data="rowsWithClassRank" border stripe empty-text="暂无结果，请先导入成绩并计算">
          <el-table-column prop="ranking" :label="calculateForm.rank_scope === 'major' ? '专业排名' : '班级排名'" width="92" align="center" sortable />
          <el-table-column prop="class_ranking" label="班内排名" width="92" align="center" />
          <el-table-column prop="student_id" label="学号" width="132" fixed />
          <el-table-column prop="student_name" label="姓名" width="92" fixed />
          <el-table-column prop="class_name" label="班级" width="105" />
          <el-table-column prop="major" label="专业" min-width="120" show-overflow-tooltip />
          <el-table-column prop="total" label="总分" width="90" align="right" sortable>
            <template #default="{ row }"><strong class="score-number">{{ scoreText(row.total) }}</strong></template>
          </el-table-column>
          <el-table-column prop="a_total" label="A" width="76" align="right"><template #default="{ row }">{{ scoreText(row.a_total) }}</template></el-table-column>
          <el-table-column prop="b" label="B" width="76" align="right"><template #default="{ row }">{{ scoreText(row.b) }}</template></el-table-column>
          <el-table-column prop="c_total" label="C" width="76" align="right"><template #default="{ row }">{{ scoreText(row.c_total) }}</template></el-table-column>
          <el-table-column prop="a1" label="A1" width="70" align="right"><template #default="{ row }">{{ scoreText(row.a1) }}</template></el-table-column>
          <el-table-column prop="a2" label="A2" width="70" align="right"><template #default="{ row }">{{ scoreText(row.a2) }}</template></el-table-column>
          <el-table-column prop="a3" label="A3" width="70" align="right"><template #default="{ row }">{{ scoreText(row.a3) }}</template></el-table-column>
          <el-table-column prop="c1" label="C1" width="70" align="right"><template #default="{ row }">{{ scoreText(row.c1) }}</template></el-table-column>
          <el-table-column prop="c2" label="C2" width="70" align="right"><template #default="{ row }">{{ scoreText(row.c2) }}</template></el-table-column>
          <el-table-column prop="c3" label="C3" width="70" align="right"><template #default="{ row }">{{ scoreText(row.c3) }}</template></el-table-column>
          <el-table-column prop="c4" label="C4" width="70" align="right"><template #default="{ row }">{{ scoreText(row.c4) }}</template></el-table-column>
          <el-table-column label="操作" width="100" fixed="right" align="center">
            <template #default="{ row }"><el-button link type="primary" @click="openDetail(row)">明细</el-button></template>
          </el-table-column>
        </el-table>
      </el-card>

      <el-alert v-if="calcSummary?.skipped?.length" type="warning" show-icon :closable="false" class="mt-4">
        <template #title>{{ calcSummary.skipped.length }} 人因缺少 B 未参与计算</template>
        <div v-for="item in calcSummary.skipped" :key="item.student_id" class="skip-line">{{ item.name }}（{{ item.student_id }}）：{{ item.message }}</div>
      </el-alert>
    </template>

    <el-drawer v-model="detailVisible" title="综测计算明细" size="min(560px, 94vw)" destroy-on-close>
      <template v-if="detailRow">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="学生">{{ detailRow.student_name || student.name }}</el-descriptions-item>
          <el-descriptions-item label="学号">{{ detailRow.student_id }}</el-descriptions-item>
          <el-descriptions-item label="总分">{{ scoreText(detailRow.total) }}</el-descriptions-item>
          <el-descriptions-item label="排名">{{ detailRow.ranking ?? '—' }}</el-descriptions-item>
          <el-descriptions-item label="A 加权">{{ scoreText(detailRow.a_weighted) }}</el-descriptions-item>
          <el-descriptions-item label="B 加权">{{ scoreText(detailRow.b_weighted) }}</el-descriptions-item>
          <el-descriptions-item label="C 加权">{{ scoreText(detailRow.c_weighted) }}</el-descriptions-item>
          <el-descriptions-item label="数据更新">{{ fullDateTimeText(detailRow.updated_at) }}</el-descriptions-item>
        </el-descriptions>

        <h3 class="drawer-title">计算依据</h3>
        <el-descriptions :column="1" border size="small">
          <el-descriptions-item label="B 来源">{{ detailRow.details?.calculation?.b_source === 'academic' ? '学年学分加权成绩' : '综测表公示学习成绩' }}</el-descriptions-item>
          <el-descriptions-item label="学业成绩 B">{{ scoreText(detailRow.details?.calculation?.academic_b) }}</el-descriptions-item>
          <el-descriptions-item label="公示学习成绩">{{ scoreText(detailRow.details?.calculation?.published_b) }}</el-descriptions-item>
          <el-descriptions-item label="使用学分">{{ scoreText(detailRow.details?.calculation?.used_credits) }}</el-descriptions-item>
          <el-descriptions-item label="计算时间">{{ fullDateTimeText(detailRow.details?.calculation?.calculated_at) }}</el-descriptions-item>
          <el-descriptions-item label="来源文件">{{ detailRow.source_file || '—' }}</el-descriptions-item>
        </el-descriptions>

        <template v-if="detailRow.details?.explanation">
          <h3 class="drawer-title">加减分说明</h3>
          <el-collapse>
            <el-collapse-item v-for="(text, key) in detailRow.details.explanation" :key="key" :title="`${String(key).toUpperCase()} 项目`" :name="key">
              <pre class="explanation-text">{{ text || '无说明' }}</pre>
            </el-collapse-item>
          </el-collapse>
        </template>
      </template>
    </el-drawer>
  </div>
</template>

<style scoped>
.zc-page { max-width: var(--content-max-width); margin: 0 auto; padding: var(--page-padding); }
.page-heading { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 20px; }
.heading-actions { display: flex; gap: 8px; flex-shrink: 0; }
.eyebrow { margin: 0 0 6px; color: var(--color-primary-600); font-size: 11px; font-weight: 700; letter-spacing: .12em; }
.page-heading h1 { margin: 0; font-size: 26px; }
.page-subtitle { margin: 8px 0 0; color: var(--text-secondary); font-size: 13px; }
.mb-4 { margin-bottom: 16px; } .mt-4 { margin-top: 16px; }
.filter-card, .table-card, .zc-card { border: 1px solid var(--border-light); border-radius: var(--radius-xl); }
.filter-card { margin-bottom: 16px; }
.filter-card :deep(.el-card__body) { padding: 18px 20px 4px; }
.year-select { width: 132px; } .semester-select { width: 120px; } .filter-select { width: 160px; }
.calculate-bar { display: flex; align-items: center; gap: 12px; padding: 13px 0 16px; border-top: 1px dashed var(--border-light); }
.calculate-copy { display: flex; flex-direction: column; gap: 3px; margin-right: auto; font-size: 12px; color: var(--text-tertiary); }
.calculate-copy strong { color: var(--text-primary); font-size: 13px; }
.b-mode-select { width: 210px; }
.rank-scope-select { width: 140px; }
.metric-row { margin-bottom: 16px; }
.metric-row .el-col { margin-bottom: 8px; }
.metric-card { display: flex; flex-direction: column; min-height: 112px; padding: 17px 19px; background: var(--bg-primary); border: 1px solid var(--border-light); border-radius: var(--radius-xl); }
.metric-card > span { color: var(--text-secondary); font-size: 12px; }
.metric-card strong { margin: 7px 0 4px; font-size: 26px; line-height: 1.1; font-variant-numeric: tabular-nums; }
.metric-card small { color: var(--text-tertiary); font-size: 11px; }
.metric-card .metric-time { font-size: 17px; margin-top: 12px; }
.score-hero { position: relative; display: grid; grid-template-columns: 1.2fr .7fr 1.3fr; gap: 24px; overflow: hidden; padding: 28px 30px; margin-bottom: 16px; border: 1px solid var(--color-primary-100); border-radius: var(--radius-2xl); background: linear-gradient(120deg, var(--color-primary-50), #fff 68%); }
.score-main { display: flex; align-items: baseline; flex-wrap: wrap; }
.score-label { width: 100%; margin-bottom: 8px; color: var(--color-primary-700); font-size: 13px; font-weight: 600; }
.score-main strong { font-size: 54px; line-height: 1; color: var(--color-primary-700); font-variant-numeric: tabular-nums; }
.score-unit { margin-left: 6px; color: var(--color-primary-600); }
.score-main p { width: 100%; margin: 12px 0 0; color: var(--text-secondary); font-size: 13px; }
.score-rank { display: flex; flex-direction: column; justify-content: center; padding-left: 24px; border-left: 1px solid var(--color-primary-100); }
.score-rank span { color: var(--text-secondary); font-size: 12px; }
.score-rank strong { margin: 4px 0; font-size: 36px; }
.score-rank small { color: var(--text-tertiary); font-size: 11px; }
.score-formula { display: flex; align-content: center; align-items: center; flex-wrap: wrap; gap: 8px; }
.score-formula span { padding: 5px 10px; border-radius: var(--radius-full); background: #fff; color: var(--color-primary-700); border: 1px solid var(--color-primary-100); font-size: 12px; }
.score-formula p { width: 100%; margin: 6px 0 0; color: var(--text-secondary); font-size: 12px; }
.content-grid { margin-bottom: 16px; }
.content-grid .el-col { margin-bottom: 12px; }
.card-title { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-weight: 600; }
.muted { color: var(--text-tertiary); font-size: 11px; font-weight: 400; }
.status-summary { display: flex; gap: 12px; margin-bottom: 16px; }
.status-summary > div { flex: 1; padding: 12px; border-radius: var(--radius-lg); background: var(--bg-secondary); text-align: center; }
.status-summary strong { display: block; font-size: 22px; color: var(--color-primary-600); }
.status-summary span { font-size: 12px; color: var(--text-secondary); }
.full-btn { width: 100%; margin-top: 8px; }
.score-number { color: var(--color-primary-700); font-variant-numeric: tabular-nums; }
.skip-line { font-size: 12px; line-height: 1.8; }
.drawer-title { margin: 24px 0 12px; font-size: 15px; }
.explanation-text { margin: 0; white-space: pre-wrap; word-break: break-word; font-family: inherit; font-size: 12px; line-height: 1.8; background: var(--bg-secondary); color: var(--text-secondary); }
@media (max-width: 1024px) { .score-hero { grid-template-columns: 1fr 1fr; } .score-formula { grid-column: 1 / -1; } .calculate-bar { flex-wrap: wrap; } .calculate-copy { width: 100%; } }
@media (max-width: 640px) { .page-heading h1 { font-size: 22px; } .score-hero { grid-template-columns: 1fr; padding: 22px; } .score-rank { padding: 16px 0 0; border-left: 0; border-top: 1px solid var(--color-primary-100); } .b-mode-select, .rank-scope-select { width: 100%; } }
</style>
