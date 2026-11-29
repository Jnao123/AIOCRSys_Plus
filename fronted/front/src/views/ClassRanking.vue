<template>
  <div class="class-ranking">
    <div class="page-header">
      <el-breadcrumb separator="/">
        <el-breadcrumb-item :to="{ path: '/teacher/dashboard' }">教师首页</el-breadcrumb-item>
        <el-breadcrumb-item>班级学生排名</el-breadcrumb-item>
      </el-breadcrumb>
      <h1 class="page-title">班级学生排名</h1>
    </div>

    <el-card class="filter-card">
      <el-form :inline="true" :model="filterForm">
        <el-form-item label="学年学期">
          <el-select v-model="filterForm.period" placeholder="全部学年学期" clearable>
            <el-option
              v-for="item in periodOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="班级">
          <el-select v-model="filterForm.className" placeholder="全部班级" clearable filterable>
            <el-option
              v-for="item in classOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="fetchRanking">查询</el-button>
          <el-button @click="resetFilter">重置</el-button>
          <el-button type="success" :loading="exporting" @click="exportRankingData">
            导出排名
          </el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-row :gutter="20" class="content-row">
      <el-col :span="16">
        <el-card>
          <template #header>
            <div class="card-header">
              <span>学生排名</span>
              <el-radio-group v-model="rankingMetric" size="small">
                <el-radio-button value="arithmetic_average">算术平均分</el-radio-button>
                <el-radio-button value="weighted_average">加权平均分</el-radio-button>
                <el-radio-button value="average_gpa">平均 GPA</el-radio-button>
              </el-radio-group>
            </div>
          </template>

          <el-table :data="rankingData" v-loading="loading" stripe>
            <el-table-column prop="rank" label="排名" width="80" />
            <el-table-column prop="student_id" label="学号" min-width="120" />
            <el-table-column prop="student_name" label="姓名" min-width="100" />
            <el-table-column prop="class_name" label="班级" min-width="130" />
            <el-table-column prop="arithmetic_average" label="算术平均分" min-width="115" sortable>
              <template #default="scope">
                <span :class="getScoreClass(scope.row.arithmetic_average)">
                  {{ formatNumber(scope.row.arithmetic_average) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column prop="weighted_average" label="加权平均分" min-width="115" sortable>
              <template #default="scope">{{ formatNumber(scope.row.weighted_average) }}</template>
            </el-table-column>
            <el-table-column prop="average_gpa" label="平均 GPA" min-width="105" sortable>
              <template #default="scope">{{ formatNumber(scope.row.average_gpa) }}</template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>

      <el-col :span="8">
        <el-card class="chart-card">
          <template #header>
            <div class="card-header"><span>前十名分布</span></div>
          </template>
          <div ref="rankingChart" class="chart-container"></div>
        </el-card>

        <el-card class="summary-card">
          <template #header>
            <div class="card-header"><span>排名统计</span></div>
          </template>
          <div class="summary-grid">
            <div class="summary-item">
              <span>学生数</span>
              <strong>{{ summaryData.totalStudents }}</strong>
            </div>
            <div class="summary-item">
              <span>最高值</span>
              <strong>{{ summaryData.highest }}</strong>
            </div>
            <div class="summary-item">
              <span>最低值</span>
              <strong>{{ summaryData.lowest }}</strong>
            </div>
            <div class="summary-item">
              <span>平均值</span>
              <strong>{{ summaryData.average }}</strong>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'
import { teacherAPI, unwrapApiData } from '@/services/api'

const loading = ref(false)
const exporting = ref(false)
const rawRankings = ref([])
const classOptions = ref([])
const rankingMetric = ref('arithmetic_average')
const rankingChart = ref(null)
let chartInstance = null

const filterForm = reactive({
  period: '',
  className: ''
})

const periodOptions = [
  { label: '2023-2024 学年第一学期', value: '2023-2024|1' },
  { label: '2023-2024 学年第二学期', value: '2023-2024|2' },
  { label: '2024-2025 学年第一学期', value: '2024-2025|1' },
  { label: '2024-2025 学年第二学期', value: '2024-2025|2' }
]

const rankingData = computed(() => {
  const metric = rankingMetric.value
  return [...rawRankings.value]
    .sort((left, right) => Number(right[metric] || 0) - Number(left[metric] || 0))
    .map((item, index) => ({ ...item, rank: index + 1 }))
})

const summaryData = computed(() => {
  const values = rankingData.value.map(item => Number(item[rankingMetric.value] || 0))
  if (!values.length) {
    return { totalStudents: 0, highest: '0.00', lowest: '0.00', average: '0.00' }
  }
  return {
    totalStudents: values.length,
    highest: formatNumber(Math.max(...values)),
    lowest: formatNumber(Math.min(...values)),
    average: formatNumber(values.reduce((sum, value) => sum + value, 0) / values.length)
  }
})

const getPeriodParams = () => {
  const [academicYear, semester] = filterForm.period ? filterForm.period.split('|') : []
  return { academic_year: academicYear, semester }
}

const fetchClasses = async () => {
  try {
    const response = await teacherAPI.getClasses()
    const classes = unwrapApiData(response)
    classOptions.value = (Array.isArray(classes) ? classes : []).map(item => ({
      label: item.name,
      value: item.name
    }))
  } catch (error) {
    console.error('获取班级列表失败:', error)
    ElMessage.error('获取班级列表失败')
  }
}

const fetchRanking = async () => {
  loading.value = true
  try {
    const response = await teacherAPI.getClassRanking({
      class_name: filterForm.className || undefined,
      ...getPeriodParams(),
      limit: 500,
      offset: 0
    })
    const data = unwrapApiData(response) || {}
    rawRankings.value = Array.isArray(data.rankings) ? data.rankings : []
  } catch (error) {
    console.error('获取学生排名失败:', error)
    rawRankings.value = []
    ElMessage.error('获取学生排名失败')
  } finally {
    loading.value = false
  }
}

const resetFilter = () => {
  filterForm.period = ''
  filterForm.className = ''
  fetchRanking()
}

const exportRankingData = async () => {
  exporting.value = true
  try {
    const blob = await teacherAPI.exportClassRanking({
      class_name: filterForm.className || undefined,
      ...getPeriodParams()
    })
    const url = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `学生排名_${filterForm.className || '全部班级'}_${new Date().toISOString().slice(0, 10)}.xlsx`
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(url)
    ElMessage.success('导出成功')
  } catch (error) {
    console.error('导出排名失败:', error)
    ElMessage.error('导出排名失败')
  } finally {
    exporting.value = false
  }
}

const renderChart = async () => {
  await nextTick()
  if (!rankingChart.value) return
  if (!chartInstance) chartInstance = echarts.init(rankingChart.value)

  const topTen = rankingData.value.slice(0, 10)
  chartInstance.setOption({
    tooltip: { trigger: 'axis' },
    grid: { left: 45, right: 15, top: 20, bottom: 70 },
    xAxis: {
      type: 'category',
      data: topTen.map(item => item.student_name || item.student_id),
      axisLabel: { rotate: 40 }
    },
    yAxis: { type: 'value' },
    series: [{
      type: 'bar',
      data: topTen.map(item => Number(item[rankingMetric.value] || 0)),
      itemStyle: { color: '#409eff' }
    }]
  }, true)
}

const formatNumber = value => Number(value || 0).toFixed(2)

const getScoreClass = score => {
  if (Number(score) >= 90) return 'score-excellent'
  if (Number(score) >= 80) return 'score-good'
  if (Number(score) >= 60) return 'score-pass'
  return 'score-fail'
}

const handleResize = () => chartInstance?.resize()

watch([rawRankings, rankingMetric], renderChart, { deep: true })

onMounted(async () => {
  window.addEventListener('resize', handleResize)
  await Promise.all([fetchClasses(), fetchRanking()])
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chartInstance?.dispose()
  chartInstance = null
})
</script>

<style scoped>
.class-ranking {
  padding: 20px;
}

.page-header {
  margin-bottom: 20px;
}

.page-title {
  margin: 12px 0 0;
  color: #303133;
  font-size: 24px;
}

.filter-card {
  margin-bottom: 20px;
}

.content-row {
  align-items: stretch;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
}

.chart-card {
  margin-bottom: 20px;
}

.chart-container {
  width: 100%;
  height: 360px;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
}

.summary-item {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px;
  background: #f5f7fa;
  border-radius: 8px;
  color: #606266;
}

.summary-item strong {
  color: #303133;
  font-size: 22px;
}

.score-excellent { color: #67c23a; font-weight: 600; }
.score-good { color: #409eff; font-weight: 600; }
.score-pass { color: #e6a23c; font-weight: 600; }
.score-fail { color: #f56c6c; font-weight: 600; }

@media (max-width: 1100px) {
  .content-row :deep(.el-col) {
    max-width: 100%;
    flex: 0 0 100%;
  }

  .chart-card {
    margin-top: 20px;
  }
}
</style>
