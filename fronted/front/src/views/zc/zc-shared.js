import { unwrapApiData } from '@/services/api'

export const DEFAULT_YEAR = '2025-2026'
export const DEFAULT_SEMESTER = 'all'

export const YEAR_OPTIONS = ['2025-2026', '2024-2025', '2023-2024']
export const SEMESTER_OPTIONS = [
  { label: '全学年', value: 'all' },
  { label: '第一学期', value: '1' },
  { label: '第二学期', value: '2' }
]

export const CATEGORY_OPTIONS = [
  { label: 'A1 基础分', value: 'A1' },
  { label: 'A2 附加分', value: 'A2' },
  { label: 'A3 扣罚分', value: 'A3' },
  { label: 'C1 科技竞赛', value: 'C1' },
  { label: 'C2 体育竞技', value: 'C2' },
  { label: 'C3 文化艺术', value: 'C3' },
  { label: 'C4 创新创业', value: 'C4' }
]

export const DECLARATION_STATUS = {
  pending: { label: '待审核', type: 'warning' },
  approved: { label: '已通过', type: 'success' },
  rejected: { label: '未通过/已撤销', type: 'info' }
}

export const ALERT_LEVELS = {
  error: { label: '错误', type: 'danger' },
  warning: { label: '警告', type: 'warning' },
  info: { label: '提示', type: 'info' }
}

export const PUBLICITY_STATUS = {
  active: { label: '进行中', type: 'success' },
  closed: { label: '已结束', type: 'info' },
  final: { label: '已定稿', type: 'primary' }
}

export const APPEAL_STATUS = {
  pending: { label: '待处理', type: 'warning' },
  accepted: { label: '已采纳', type: 'success' },
  rejected: { label: '未采纳', type: 'info' }
}

export const asList = (response) => {
  const data = unwrapApiData(response)
  if (Array.isArray(data)) return data
  if (!data || typeof data !== 'object') return []
  return data.items || data.rows || data.results || data.records || data.list || []
}

export const asData = (response) => unwrapApiData(response)

export const cleanParams = (params) => Object.fromEntries(
  Object.entries(params || {}).filter(([, value]) => value !== '' && value !== null && value !== undefined)
)

export const queryParams = (filters) => cleanParams(filters)

export const errorText = (error, fallback = '请求失败，请稍后重试') => (
  error?.message || error?.details?.[0]?.message || fallback
)

export const scoreText = (value, digits = 2) => {
  if (value === null || value === undefined || value === '') return '—'
  const number = Number(value)
  return Number.isFinite(number) ? String(Number(number.toFixed(digits))) : '—'
}

export const dateTimeText = (value) => {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit'
  }).format(date)
}

export const fullDateTimeText = (value) => {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit'
  }).format(date)
}

export const formatParams = (params) => {
  if (!params || Object.keys(params).length === 0) return '—'
  const labels = {
    value: '分值', count: '次数', award: '奖项', rank: '名次',
    category: '类别', level: '级别', order: '作者排序', kind: '成果类型'
  }
  return Object.entries(params)
    .filter(([, value]) => value !== null && value !== undefined && value !== '')
    .map(([key, value]) => `${labels[key] || key}: ${value}`)
    .join('；') || '—'
}

export const studentResultColumns = [
  { prop: 'student_id', label: '学号', width: 132 },
  { prop: 'student_name', label: '姓名', width: 96 },
  { prop: 'class_name', label: '班级', width: 110 },
  { prop: 'major', label: '专业', minWidth: 120 }
]
