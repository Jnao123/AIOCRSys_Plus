<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, UploadFilled, DocumentChecked, WarningFilled } from '@element-plus/icons-vue'
import { zcAPI } from '@/services/api'
import {
  DEFAULT_YEAR, YEAR_OPTIONS, SEMESTER_OPTIONS, asList, asData,
  errorText, fullDateTimeText
} from './zc-shared'

const loadingBatches = ref(false)
const uploadingKind = ref('')
const batches = ref([])
const latestBatch = ref(null)
const activeKind = ref('grades')
const uploadForms = reactive({
  grades: { file: null, academic_year: DEFAULT_YEAR, semester: 'all', create_missing: true },
  components: { file: null, academic_year: DEFAULT_YEAR, semester: 'all', create_missing: true }
})

const kindMeta = {
  grades: { label: '学业成绩', title: '成绩导入', description: '读取学号、姓名、学分加权平均分、班级、专业和总学分，用于 B 的学业成绩计算。', endpoint: '/import/grades' },
  components: { label: '综测分项', title: '综测表导入', description: '读取 A1–A3、学习成绩 B、C1–C4 及人工合计值；保留原值用于不一致告警。', endpoint: '/import/components' }
}

const visibleErrors = ref([])
const visibleWarnings = ref([])
const reportDialog = ref(false)
const reportBatch = ref(null)

function handleFile(kind, uploadFile) {
  uploadForms[kind].file = uploadFile.raw || null
}

function removeFile(kind) {
  uploadForms[kind].file = null
}

async function upload(kind) {
  const form = uploadForms[kind]
  if (!form.file) {
    ElMessage.warning(`请选择${kindMeta[kind].label} Excel 文件`)
    return
  }
  if (!/\.(xlsx|xlsm)$/i.test(form.file.name)) {
    ElMessage.warning('仅支持 .xlsx / .xlsm 文件')
    return
  }
  if (form.file.size > 15 * 1024 * 1024) {
    ElMessage.warning('文件不能超过 15MB')
    return
  }
  uploadingKind.value = kind
  try {
    const data = asData(await zcAPI[kind === 'grades' ? 'importGrades' : 'importComponents'](form.file, {
      academic_year: form.academic_year,
      semester: form.semester,
      create_missing: form.create_missing
    }))
    latestBatch.value = data?.batch || null
    activeKind.value = kind
    visibleErrors.value = latestBatch.value?.report?.errors || []
    visibleWarnings.value = latestBatch.value?.report?.warnings || []
    ElMessage.success(`${kindMeta[kind].label}导入完成：成功 ${latestBatch.value?.success_rows ?? 0} 行，失败 ${latestBatch.value?.error_rows ?? 0} 行`)
    form.file = null
    await loadBatches()
  } catch (error) {
    ElMessage.error(errorText(error, '导入失败，请检查文件结构'))
  } finally {
    uploadingKind.value = ''
  }
}

async function loadBatches() {
  loadingBatches.value = true
  try {
    batches.value = asList(await zcAPI.getImportBatches({ limit: 100 }))
  } catch (error) {
    ElMessage.error(errorText(error, '导入批次加载失败'))
    batches.value = []
  } finally {
    loadingBatches.value = false
  }
}

function showReport(batch) {
  reportBatch.value = batch
  reportDialog.value = true
}

function errorsOf(batch) {
  return batch?.report?.errors || []
}

function warningsOf(batch) {
  return batch?.report?.warnings || []
}

onMounted(loadBatches)
</script>

<template>
  <div class="zc-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">DATA IMPORT</p>
        <h1>数据导入</h1>
        <p class="page-subtitle">导入学业成绩与综测计算表，逐行保留校验错误；重复学号按学年学期幂等更新。</p>
      </div>
      <el-button :icon="Refresh" :loading="loadingBatches" @click="loadBatches">刷新批次</el-button>
    </header>

    <el-alert title="文件要求：.xlsx / .xlsm，最大 15MB。前 15 行内自动识别表头；成绩表至少包含学号、姓名、学分加权平均分。" type="info" :closable="false" show-icon class="mb-4" />

    <el-row :gutter="16" class="upload-grid">
      <el-col v-for="kind in ['grades', 'components']" :key="kind" :lg="12">
        <el-card shadow="never" class="upload-card">
          <template #header>
            <div class="upload-title">
              <span class="upload-icon"><el-icon><DocumentChecked v-if="kind === 'grades'" /><UploadFilled v-else /></el-icon></span>
              <div><strong>{{ kindMeta[kind].title }}</strong><small>{{ kindMeta[kind].endpoint }}</small></div>
            </div>
          </template>
          <p class="upload-description">{{ kindMeta[kind].description }}</p>
          <el-form label-width="76px">
            <el-form-item label="学年">
              <el-select v-model="uploadForms[kind].academic_year" filterable allow-create class="year-control">
                <el-option v-for="year in YEAR_OPTIONS" :key="year" :label="year" :value="year" />
              </el-select>
            </el-form-item>
            <el-form-item label="学期">
              <el-select v-model="uploadForms[kind].semester" class="year-control">
                <el-option v-for="item in SEMESTER_OPTIONS" :key="item.value" v-bind="item" />
              </el-select>
            </el-form-item>
            <el-form-item label="学生档案">
              <el-switch v-model="uploadForms[kind].create_missing" active-text="缺失时自动建档" />
            </el-form-item>
          </el-form>
          <el-upload
            drag
            :auto-upload="false"
            :show-file-list="false"
            accept=".xlsx,.xlsm"
            :on-change="file => handleFile(kind, file)"
          >
            <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
            <div class="el-upload__text">将文件拖到此处，或<em>点击选择</em></div>
            <template #tip><div class="el-upload__tip">仅支持 Excel 文件，不会在选择文件时自动上传</div></template>
          </el-upload>
          <div v-if="uploadForms[kind].file" class="selected-file">
            <span>{{ uploadForms[kind].file.name }}</span>
            <el-button link type="danger" @click="removeFile(kind)">移除</el-button>
          </div>
          <el-button
            type="primary"
            class="upload-button"
            :loading="uploadingKind === kind"
            :disabled="!uploadForms[kind].file"
            @click="upload(kind)"
          >
            {{ uploadingKind === kind ? '正在导入并校验…' : `开始导入${kindMeta[kind].label}` }}
          </el-button>
        </el-card>
      </el-col>
    </el-row>

    <el-card v-if="latestBatch" shadow="never" class="result-card">
      <template #header><div class="card-title"><span>最近一次导入结果</span><el-tag :type="latestBatch.error_rows ? 'warning' : 'success'">{{ latestBatch.status }}</el-tag></div></template>
      <el-row :gutter="16">
        <el-col :xs="8"><div class="batch-stat"><strong>{{ latestBatch.total_rows }}</strong><span>读取数据行</span></div></el-col>
        <el-col :xs="8"><div class="batch-stat success"><strong>{{ latestBatch.success_rows }}</strong><span>成功写入</span></div></el-col>
        <el-col :xs="8"><div class="batch-stat error"><strong>{{ latestBatch.error_rows }}</strong><span>失败行</span></div></el-col>
      </el-row>
      <p class="batch-file">{{ latestBatch.filename }} · 表头第 {{ latestBatch.report?.header_row || '—' }} 行 · {{ latestBatch.academic_year }} / {{ latestBatch.semester }}</p>
      <el-alert v-if="visibleErrors.length" type="error" :closable="false" show-icon class="report-alert">
        <template #title>{{ visibleErrors.length }} 行未导入，可展开查看行号与原因</template>
        <div v-for="(item, index) in visibleErrors.slice(0, 5)" :key="index" class="error-line">
          第 {{ item.row }} 行 · {{ item.student_id || '无学号' }} {{ item.name }}：{{ item.message }}
        </div>
        <el-button link type="primary" @click="showReport(latestBatch)">查看完整错误报告</el-button>
      </el-alert>
      <el-alert v-if="visibleWarnings.length" type="warning" :closable="false" show-icon class="report-alert">
        <template #title>{{ visibleWarnings.length }} 条建档提示</template>
        <div v-for="(item, index) in visibleWarnings.slice(0, 3)" :key="index" class="error-line">第 {{ item.row }} 行 · {{ item.student_id }}：{{ item.message }}</div>
      </el-alert>
      <el-result v-if="!visibleErrors.length" icon="success" title="全部数据行导入成功" sub-title="可前往综测工作台执行计算；人工合计值与系统计算不一致时会生成告警。" />
    </el-card>

    <el-card shadow="never" class="table-card">
      <template #header><div class="card-title"><span>导入批次</span><span class="muted">最近 100 次</span></div></template>
      <el-table v-loading="loadingBatches" :data="batches" border stripe empty-text="暂无导入批次">
        <el-table-column label="类型" width="100">
          <template #default="{ row }"><el-tag :type="row.kind === 'grades' ? 'primary' : 'success'">{{ kindMeta[row.kind]?.label || row.kind }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="filename" label="文件" min-width="190" show-overflow-tooltip />
        <el-table-column label="学年学期" width="160">
          <template #default="{ row }">{{ row.academic_year }} / {{ row.semester }}</template>
        </el-table-column>
        <el-table-column prop="total_rows" label="总行数" width="86" align="center" />
        <el-table-column prop="success_rows" label="成功" width="76" align="center">
          <template #default="{ row }"><span class="success-text">{{ row.success_rows }}</span></template>
        </el-table-column>
        <el-table-column prop="error_rows" label="失败" width="76" align="center">
          <template #default="{ row }"><span :class="{ 'error-text': row.error_rows }">{{ row.error_rows }}</span></template>
        </el-table-column>
        <el-table-column prop="operator" label="操作人" width="110" />
        <el-table-column label="时间" width="150">
          <template #default="{ row }">{{ fullDateTimeText(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="报告" width="100" fixed="right" align="center">
          <template #default="{ row }">
            <el-button link type="primary" @click="showReport(row)">逐行明细</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="reportDialog" title="导入校验报告" width="min(760px, 94vw)" destroy-on-close>
      <template v-if="reportBatch">
        <el-descriptions :column="3" border size="small" class="mb-4">
          <el-descriptions-item label="文件">{{ reportBatch.filename }}</el-descriptions-item>
          <el-descriptions-item label="成功">{{ reportBatch.success_rows }}</el-descriptions-item>
          <el-descriptions-item label="失败">{{ reportBatch.error_rows }}</el-descriptions-item>
        </el-descriptions>
        <h3 class="report-heading"><el-icon><WarningFilled /></el-icon> 错误行（{{ errorsOf(reportBatch).length }}）</h3>
        <el-table :data="errorsOf(reportBatch)" border max-height="300" empty-text="没有错误行" size="small">
          <el-table-column prop="row" label="Excel 行号" width="100" />
          <el-table-column prop="student_id" label="学号" width="140" />
          <el-table-column prop="name" label="姓名" width="100" />
          <el-table-column prop="message" label="失败原因" min-width="240" show-overflow-tooltip />
        </el-table>
        <h3 class="report-heading">警告 / 自动建档（{{ warningsOf(reportBatch).length }}）</h3>
        <el-table :data="warningsOf(reportBatch)" border max-height="220" empty-text="没有警告" size="small">
          <el-table-column prop="row" label="Excel 行号" width="100" />
          <el-table-column prop="student_id" label="学号" width="140" />
          <el-table-column prop="message" label="提示" min-width="240" show-overflow-tooltip />
        </el-table>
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
.upload-grid { margin-bottom: 16px; }
.upload-grid .el-col { margin-bottom: 12px; }
.upload-card, .result-card, .table-card { border: 1px solid var(--border-light); border-radius: var(--radius-xl); height: 100%; }
.upload-title { display: flex; align-items: center; gap: 10px; }
.upload-icon { display: inline-flex; align-items: center; justify-content: center; width: 34px; height: 34px; border-radius: var(--radius-lg); background: var(--color-primary-50); color: var(--color-primary-600); font-size: 18px; }
.upload-title strong, .upload-title small { display: block; }
.upload-title small { margin-top: 3px; color: var(--text-tertiary); font-family: var(--font-family-mono); font-size: 10px; }
.upload-description { min-height: 44px; margin: 0 0 16px; color: var(--text-secondary); font-size: 12px; }
.year-control { width: 100%; }
.upload-card :deep(.el-upload-dragger) { padding: 22px 16px; border-radius: var(--radius-lg); }
.upload-card :deep(.el-icon--upload) { font-size: 38px; margin-bottom: 8px; color: var(--color-primary-400); }
.selected-file { display: flex; justify-content: space-between; gap: 10px; margin-top: 10px; padding: 8px 10px; background: var(--color-primary-50); border-radius: var(--radius-md); color: var(--color-primary-700); font-size: 12px; }
.selected-file span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.upload-button { width: 100%; margin-top: 14px; }
.result-card { margin-bottom: 16px; }
.card-title { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-weight: 600; }
.muted { color: var(--text-tertiary); font-size: 11px; font-weight: 400; }
.batch-stat { padding: 12px; text-align: center; background: var(--bg-secondary); border-radius: var(--radius-lg); }
.batch-stat strong { display: block; font-size: 26px; }
.batch-stat span { color: var(--text-secondary); font-size: 12px; }
.batch-stat.success strong { color: var(--color-success-600); }
.batch-stat.error strong { color: var(--color-error-600); }
.batch-file { margin: 12px 0 0; color: var(--text-tertiary); font-size: 12px; }
.report-alert { margin-top: 14px; }
.error-line { font-size: 12px; line-height: 1.8; }
.table-card { margin-top: 0; }
.success-text { color: var(--color-success-600); font-weight: 600; }
.error-text { color: var(--color-error-600); font-weight: 600; }
.report-heading { display: flex; align-items: center; gap: 6px; margin: 18px 0 10px; font-size: 14px; }
@media (max-width: 768px) { .page-heading h1 { font-size: 22px; } }
</style>
