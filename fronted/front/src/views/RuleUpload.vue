<template>
  <div class="rule-upload">
    <!-- 使用通用文件上传组件 -->
    <FileUpload
      title="规则资料上传"
      description="上传综测规则文档或学科竞赛名称列表，系统将立即解析并写入规则库"
      accept-types=".pdf,.docx,.txt,.xlsx"
      accept-tip="综测规则支持 PDF、DOCX、TXT；竞赛名称列表支持 XLSX；单个文件不超过50MB"
      submit-button-text="上传并解析"
      :max-size-m-b="50"
      :allowed-mime-types="allowedMimeTypes"
      :initial-form="initialForm"
      :submit-handler="submitHandler"
      :validator="validateForm"
      @file-change="handleFileChange"
      @submit-success="handleSubmitSuccess"
    >
      <template #form-fields="{ form }">
        <el-form-item label="资料类型">
          <el-radio-group v-model="form.documentType">
            <el-radio-button value="comprehensive">综测规则</el-radio-button>
            <el-radio-button value="competition">学科竞赛名单</el-radio-button>
          </el-radio-group>
        </el-form-item>

        <el-alert
          v-if="form.documentType === 'competition'"
          title="上传 XLSX 后将更新系统使用的学科竞赛名称列表，并替换对应向量索引。"
          type="warning"
          :closable="false"
          show-icon
          class="upload-notice"
        />

        <el-form-item v-if="form.documentType === 'comprehensive'" label="规则名称">
          <el-input 
            v-model="form.ruleName" 
            placeholder="请输入规则名称，如：2025年计算机学院综测实施细则"
          />
        </el-form-item>
        
        <el-form-item v-if="form.documentType === 'comprehensive'" label="适用学年">
          <el-select v-model="form.academicYear" placeholder="请选择适用学年">
            <el-option label="2024-2025学年" value="2024-2025" />
            <el-option label="2025-2026学年" value="2025-2026" />
            <el-option label="2026-2027学年" value="2026-2027" />
          </el-select>
        </el-form-item>
        
        <el-form-item label="规则描述">
          <el-input 
            v-model="form.description" 
            type="textarea" 
            placeholder="请输入规则描述，如：本规则适用于2023-2024学年本科生综合素质测评"
          />
        </el-form-item>
      </template>
      
      <template #ai-info>
        <AIInfoCard
          title="AI 规则解析说明"
          :steps="[
            '使用文档解析技术提取规则内容',
            '通过大模型理解规则结构和评分标准',
            '自动识别各类加分项和扣分项',
            '生成结构化规则数据用于综测计算'
          ]"
          :tech-tags="[
            { text: '文档解析', type: 'primary' },
            { text: '大模型理解', type: 'success' },
            { text: '规则提取', type: 'warning' }
          ]"
        />
      </template>
    </FileUpload>
  </div>
</template>

<script setup>
import { ElMessage } from 'element-plus'
import FileUpload from '@/components/FileUpload.vue'
import AIInfoCard from '@/components/AIInfoCard.vue'
import { adminAPI } from '@/services/api'

const emit = defineEmits(['uploaded'])

const allowedMimeTypes = [
  'application/pdf',
  'application/octet-stream',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'text/plain',
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
]

// 初始表单数据
const initialForm = {
  documentType: 'comprehensive',
  ruleName: '',
  academicYear: '',
  description: ''
}

// 表单验证
const validateForm = (form) => {
  if (form.documentType === 'comprehensive' && !form.ruleName) {
    ElMessage.warning('请输入规则名称')
    return false
  }
  if (form.documentType === 'comprehensive' && !form.academicYear) {
    ElMessage.warning('请选择适用学年')
    return false
  }
  return true
}

// 提交处理函数
const submitHandler = async (form, file, onProgress) => {
  const extension = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
  if (form.documentType === 'competition' && extension !== '.xlsx') {
    throw new Error('学科竞赛名称列表必须使用 XLSX 格式')
  }
  if (form.documentType === 'comprehensive' && extension === '.xlsx') {
    throw new Error('综测规则请上传 PDF、DOCX 或 TXT 文件')
  }

  const descriptionParts = [form.description]
  if (form.documentType === 'comprehensive') {
    descriptionParts.unshift(form.ruleName, form.academicYear)
  }

  return adminAPI.uploadRuleDocument(
    file,
    descriptionParts.filter(Boolean).join('；'),
    onProgress,
    form.documentType
  )
}

// 文件变化处理
const handleFileChange = (file, fileList) => {
  console.log('文件列表变化:', fileList)
}

// 提交成功处理
const handleSubmitSuccess = () => {
  emit('uploaded')
}
</script>

<style scoped>
.rule-upload {
  padding: 20px;
}

.upload-notice {
  margin-bottom: 18px;
}
</style>
