import { describe, it, expect, afterEach } from 'vitest'
import AxiosMockAdapter from 'axios-mock-adapter'
import { routes } from '@/router'
import api, { zcAPI, unwrapApiData, zcDownloadFilename } from '@/services/api'
import { getRoleHome } from '@/utils/role-home'

const findRoute = (path, list = routes) => {
  for (const item of list) {
    if (item.path === path) return item
    if (item.children) {
      const child = item.children.find(child => `${item.path}/${child.path}`.replace(/\/+/g, '/') === path)
      if (child) return child
    }
  }
  return undefined
}

const expectedRoles = {
  '/xsd': ['student'],
  '/js': ['teacher'],
  '/gly': ['admin'],
  '/clsc': ['student'],
  '/sb': ['student', 'teacher', 'admin'],
  '/zs': ['student', 'teacher', 'admin'],
  '/cjdr': ['teacher', 'admin'],
  '/gj': ['teacher', 'admin'],
  '/gs': ['student', 'teacher', 'admin']
}

describe('短路由契约', () => {
  it.each(Object.entries(expectedRoles))('%s 真实组件与角色元信息正确', (path, roles) => {
    const item = findRoute(path)
    expect(item).toBeTruthy()
    expect(typeof item.component).toBe('function')
    expect(item.meta.requiresAuth).toBe(true)
    expect(item.meta.roles).toEqual(roles)
  })

  it('所有懒加载组件文件都真实存在', async () => {
    const componentRoutes = []
    const collect = list => list.forEach(item => {
      if (typeof item.component === 'function') componentRoutes.push(item)
      if (item.children) collect(item.children)
    })
    collect(routes)

    for (const item of componentRoutes) {
      // 直接执行路由懒加载器，既验证工厂可调用，也验证目标 SFC 真实存在且可编译。
      const module = await item.component()
      expect(module.default, item.path).toBeTruthy()
    }
  })

  it.each([
    '/student/dashboard', '/student/upload', '/student/results',
    '/teacher/dashboard', '/teacher/upload', '/teacher/students', '/teacher/analysis',
    '/teacher/visualization', '/teacher/ranking', '/teacher/results',
    '/admin/dashboard', '/admin/upload', '/admin/rules',
    '/admin/comprehensive-score-config', '/admin/database', '/admin/license', '/admin/system-monitor',
    '/upload/material', '/upload/score', '/upload/rule', '/results'
  ])('旧地址 %s 仍可访问', path => {
    const item = findRoute(path)
    expect(item).toBeTruthy()
    expect(item.component || item.redirect).toBeTruthy()
  })

  it('角色首页映射到新短地址', () => {
    expect(getRoleHome('student')).toBe('/xsd')
    expect(getRoleHome('teacher')).toBe('/js')
    expect(getRoleHome('admin')).toBe('/gly')
  })
})

describe('综测 API 契约', () => {
  const mock = new AxiosMockAdapter(api)

  afterEach(() => mock.reset())

  it('规则与结果接口使用 /v1/zc 前缀并保留响应体', async () => {
    mock.onGet('/v1/zc/rules').reply(200, { success: true, data: { items: { A1_TEST: {} } } })
    const rules = await zcAPI.getRules()
    expect(rules.success).toBe(true)
    expect(unwrapApiData(rules).items.A1_TEST).toBeTruthy()

    mock.onGet('/v1/zc/results').reply(config => {
      expect(config.params).toMatchObject({ academic_year: '2025-2026', semester: 'all' })
      return [200, { success: true, data: [] }]
    })
    const result = await zcAPI.getResults({ academic_year: '2025-2026', semester: 'all' })
    expect(unwrapApiData(result)).toEqual([])
  })

  it('计算、审核、告警、公示与申诉走约定方法和路径', async () => {
    mock.onPost('/v1/zc/calculate').reply(config => {
      expect(JSON.parse(config.data)).toMatchObject({ b_mode: 'auto', semester: 'all' })
      return [200, { success: true, data: { calculated: 2 } }]
    })
    const calc = await zcAPI.calculate({ academic_year: '2025-2026', semester: 'all', b_mode: 'auto' })
    expect(unwrapApiData(calc).calculated).toBe(2)

    mock.onPost('/v1/zc/declarations/7/review').reply(config => {
      expect(JSON.parse(config.data)).toEqual({ status: 'approved', approved_score: 5 })
      return [200, { success: true, data: { id: 7 } }]
    })
    await zcAPI.reviewDeclaration(7, { status: 'approved', approved_score: 5 })

    mock.onPost('/v1/zc/alerts/9/resolve').reply(200, { success: true, data: { resolved: true } })
    await zcAPI.resolveAlert(9)

    mock.onPost('/v1/zc/appeals/3/handle').reply(200, { success: true, data: {} })
    await zcAPI.handleAppeal(3, { status: 'accepted', reply: '同意', recalculate: true })

    expect(mock.history.post.map(item => item.url)).toEqual([
      '/v1/zc/calculate',
      '/v1/zc/declarations/7/review',
      '/v1/zc/alerts/9/resolve',
      '/v1/zc/appeals/3/handle'
    ])
  })

  it('成绩导入构造 multipart 必要字段', async () => {
    const file = new File(['excel'], 'grades.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    })
    mock.onPost('/v1/zc/import/grades').reply(config => {
      expect(config.headers['Content-Type']).toContain('multipart/form-data')
      expect(config.data).toBeInstanceOf(FormData)
      expect(config.data.get('file').name).toBe('grades.xlsx')
      expect(config.data.get('academic_year')).toBe('2025-2026')
      expect(config.data.get('semester')).toBe('all')
      expect(config.data.get('create_missing')).toBe('true')
      return [200, { success: true, data: { batch: { success_rows: 1 } } }]
    })
    const response = await zcAPI.importGrades(file, {})
    expect(unwrapApiData(response).batch.success_rows).toBe(1)
  })

  it('下载保留完整响应头，文件名支持 UTF-8 Content-Disposition', () => {
    const filename = zcDownloadFilename({
      'content-disposition': "attachment; filename*=UTF-8''%E7%BB%BC%E6%B5%8B%E7%BB%93%E6%9E%9C_2025-2026_all.xlsx"
    })
    expect(filename).toBe('综测结果_2025-2026_all.xlsx')
    expect(zcDownloadFilename({}, 'fallback.xlsx')).toBe('fallback.xlsx')
  })
})
