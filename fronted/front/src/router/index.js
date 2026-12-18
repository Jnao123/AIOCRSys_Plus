import { createRouter, createWebHistory } from 'vue-router'
import { useUserStore } from '@/store'
import { ElMessage } from 'element-plus'
import { getRoleHome } from '@/utils/role-home'

// 开发模式配置：允许访问登录注册页面
const DISABLE_AUTH = import.meta.env.VITE_DISABLE_AUTH === 'true'
const TEACHER_ADMIN = ['teacher', 'admin']
const ALL_ROLES = ['student', 'teacher', 'admin']

const Login = () => import('../views/Login.vue')
const ForgotPassword = () => import('../views/ForgotPassword.vue')
const Home = () => import('../views/Home.vue')
const Forbidden = () => import('../views/Forbidden.vue')
const StudentDashboard = () => import('../views/StudentDashboard.vue')
const TeacherDashboard = () => import('../views/TeacherDashboard.vue')
const AdminDashboard = () => import('../views/AdminDashboard.vue')
const MaterialUpload = () => import('../views/MaterialUpload.vue')
const Analysis = () => import('../views/Analysis.vue')
const ResultList = () => import('../views/ResultList.vue')
const RuleUpload = () => import('../views/RuleUpload.vue')
const ScoreUpload = () => import('../views/ScoreUpload.vue')
const ScoreAnalysis = () => import('../views/ScoreAnalysis.vue')
const DatabaseManager = () => import('../components/DatabaseManager.vue')
const ComprehensiveScoreConfig = () => import('../views/ComprehensiveScoreConfig.vue')
const LicenseManagement = () => import('../views/LicenseManagement.vue')
const SystemMonitor = () => import('../views/SystemMonitor.vue')
const StudentList = () => import('../views/StudentList.vue')
const ScoreVisualization = () => import('../views/ScoreVisualization.vue')
const ClassRanking = () => import('../views/ClassRanking.vue')
const ZcResult = () => import('../views/zc/ZcResult.vue')
const ZcDeclarations = () => import('../views/zc/ZcDeclarations.vue')
const ZcImport = () => import('../views/zc/ZcImport.vue')
const ZcAlerts = () => import('../views/zc/ZcAlerts.vue')
const ZcPublicity = () => import('../views/zc/ZcPublicity.vue')

const route = (path, name, component, roles, title, extra = {}) => ({
  path,
  name,
  component,
  meta: { requiresAuth: true, title, ...(roles ? { roles } : {}), ...extra }
})

const redirect = (path, name, to, roles = ALL_ROLES, extraMeta = {}) => ({
  path,
  name,
  redirect: to,
  meta: { requiresAuth: true, roles, ...extraMeta }
})

// 导出路由定义供轻量契约测试使用，测试无需挂载应用。
export const routes = [
  { path: '/login', name: 'Login', component: Login, meta: { requiresAuth: false } },
  { path: '/forgot-password', name: 'ForgotPassword', component: ForgotPassword, meta: { requiresAuth: false } },
  { path: '/', name: 'Root', component: Home, meta: { requiresAuth: true } },
  route('/403', 'Forbidden', Forbidden, null, '无权访问'),

  // 短路由与角色首页
  route('/xsd', 'StudentHome', StudentDashboard, ['student'], '学生主页'),
  route('/js', 'TeacherHome', TeacherDashboard, ['teacher'], '教师主页'),
  route('/gly', 'AdminHome', AdminDashboard, ['admin'], '管理员主页'),
  route('/clsc', 'MaterialUploadShort', MaterialUpload, ['student'], '材料上传', { menu: '/clsc' }),
  route('/zs', 'ZcResult', ZcResult, ALL_ROLES, '综测结果', { menu: '/zs' }),
  route('/sb', 'ZcDeclarations', ZcDeclarations, ALL_ROLES, '项目申报与审核', { menu: '/sb' }),
  route('/cjdr', 'ZcImport', ZcImport, TEACHER_ADMIN, '综测数据导入', { menu: '/cjdr' }),
  route('/gj', 'ZcAlerts', ZcAlerts, TEACHER_ADMIN, '异常告警', { menu: '/gj' }),
  route('/gs', 'ZcPublicity', ZcPublicity, ALL_ROLES, '公示与申诉', { menu: '/gs' }),

  // 旧角色首页与综测入口：直接指向新地址，避免多次跳转。
  redirect('/student/dashboard', 'StudentDashboard', '/xsd', ['student']),
  redirect('/student/upload', 'StudentUpload', '/clsc', ['student']),
  redirect('/student/results', 'StudentResults', '/zs', ['student']),
  route('/student/analysis', 'StudentAnalysis', Analysis, ['student'], '材料分析', { menu: '/analysis/material' }),

  redirect('/teacher/dashboard', 'TeacherDashboard', '/js', ['teacher']),
  redirect('/teacher/upload', 'TeacherScoreUploadRedirect', '/upload/score', ['teacher']),
  route('/teacher/students', 'StudentList', StudentList, ['teacher'], '学生列表', { menu: '/teacher/students' }),
  route('/teacher/analysis', 'TeacherScoreAnalysis', ScoreAnalysis, ['teacher'], '成绩分析', { menu: '/analysis/score' }),
  route('/teacher/visualization', 'ScoreVisualization', ScoreVisualization, ['teacher'], '成绩可视化分析', { menu: '/teacher/visualization' }),
  route('/teacher/ranking', 'ClassRanking', ClassRanking, ['teacher'], '班级排名'),
  redirect('/teacher/results', 'TeacherResults', '/zs', ['teacher']),

  redirect('/admin/dashboard', 'AdminDashboard', '/gly', ['admin']),
  redirect('/admin/upload', 'AdminRuleUpload', '/upload/rule', ['admin']),
  redirect('/admin/rules', 'AdminRules', '/upload/rule', ['admin']),
  route('/admin/database', 'DatabaseManager', DatabaseManager, ['admin'], '数据库管理', { menu: '/admin/database' }),
  route('/admin/comprehensive-score-config', 'ComprehensiveScoreConfig', ComprehensiveScoreConfig, ['admin'], '综测配置管理', { menu: '/admin/comprehensive-score-config' }),
  route('/admin/license', 'LicenseManagement', LicenseManagement, ['admin'], '授权码管理', { menu: '/admin/license' }),
  route('/admin/system-monitor', 'SystemMonitor', SystemMonitor, ['admin'], '系统监控', { menu: '/admin/system-monitor' }),

  // 保留原有通用上传、分析页面。
  {
    path: '/upload',
    name: 'Upload',
    redirect: '/upload/material',
    meta: { requiresAuth: true },
    children: [
      route('material', 'MaterialUpload', MaterialUpload, ['student'], '材料上传', { menu: '/clsc' }),
      route('rule', 'RuleUpload', RuleUpload, ['admin'], '规则上传', { menu: '/upload/rule' }),
      route('score', 'ScoreUpload', ScoreUpload, ['teacher'], '成绩上传', { menu: '/upload/score' })
    ]
  },
  {
    path: '/analysis',
    name: 'Analysis',
    redirect: '/analysis/material',
    meta: { requiresAuth: true },
    children: [
      route('material', 'MaterialAnalysis', Analysis, ALL_ROLES, '材料分析', { menu: '/analysis/material' }),
      route('score', 'ScoreAnalysis', ScoreAnalysis, TEACHER_ADMIN, '成绩分析', { menu: '/analysis/score' })
    ]
  },

  // 旧结果页统一进入真实综测工作台；原静态结果组件仍保留给其他内部引用。
  redirect('/results', 'ResultList', '/zs', ALL_ROLES),

  // 兼容旧入口的快捷别名（不产生循环重定向）。
  redirect('/xs', 'StudentShortAlias', '/xsd', ['student']),
  redirect('/js-home', 'TeacherHomeAlias', '/js', ['teacher']),
  redirect('/admin', 'AdminRoot', '/gly', ['admin']),
  redirect('/student', 'StudentRoot', '/xsd', ['student']),
  redirect('/teacher', 'TeacherRoot', '/js', ['teacher']),

  { path: '/:pathMatch(.*)*', name: 'NotFound', redirect: '/' }
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 })
})

router.beforeEach((to, from, next) => {
  const userStore = useUserStore()
  const isAuthenticated = userStore.checkAuth()
  const role = userStore.userInfo.role

  document.title = to.meta.title ? `${to.meta.title} - 综测系统` : '综测系统'

  if (DISABLE_AUTH) {
    if (to.path === '/login' || to.path === '/forgot-password') {
      next()
      return
    }
    if (!isAuthenticated) {
      userStore.login({
        id: 'dev_admin', username: 'dev_admin', name: '开发模式', role: 'admin', roleName: '管理员'
      }, 'dev-token')
      if (to.path === '/') {
        next('/gly')
        return
      }
    }
    next()
    return
  }

  if (to.path === '/' && isAuthenticated) {
    next(getRoleHome(role))
    return
  }

  if (to.path === '/login' && isAuthenticated) {
    next(getRoleHome(role))
    return
  }

  if (to.meta.requiresAuth && !isAuthenticated) {
    ElMessage.warning('请先登录')
    next('/login')
    return
  }

  if (to.meta.roles && isAuthenticated && !to.meta.roles.includes(role)) {
    ElMessage.error('您没有权限访问此页面')
    next('/403')
    return
  }

  next()
})

export default router
