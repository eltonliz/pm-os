import React, { useMemo, useState } from 'react';
import { PrdDrawer, type PrdPageSpec, type PrdRoleMeta } from './components/PrdDrawer';
import { UseCaseBadge, UseCaseInspectionProvider } from './components/UseCaseBadge';

const SYSTEMS = [
  { id: 'SYS_MAIN', label: '主业务工作台 (PC)' },
];

const ROLES: PrdRoleMeta[] = [
  { id: 'ROLE_ADMIN', label: '系统管理员', scopeAccess: 'ALL', maskCost: false, allowedPages: ['ALL'] },
  { id: 'ROLE_OPS', label: '业务运营', scopeAccess: 'ALL', maskCost: true, allowedPages: ['dashboard', 'blueprint', 'orders'] },
];

const MENU_ITEMS = [
  { id: 'dashboard', systemId: 'SYS_MAIN', l1: '工作台', l2: '概览', label: '经营驾驶舱' },
  { id: 'blueprint', systemId: 'SYS_MAIN', l1: '工作台', l2: '全景蓝图', label: '全链路业务流程图' },
  { id: 'orders', systemId: 'SYS_MAIN', l1: '核心业务', l2: '单据管理', label: '业务单据台账' },
];

const PRD_PAGE_SPECS: Record<string, PrdPageSpec> = {
  dashboard: {
    title: '经营驾驶舱',
    summary: '实时汇总核心指标与待处理单据，严禁写死静态数字。',
    actions: [{ btn: '穿透 KPI 卡片', trigger: 'onClick', guard: '检查目标页角色准入', result: '跳入对应业务台账', error: '无权提示' }],
    sevenStates: [{ state: '正常态', desc: '实时展示聚合指标与趋势' }],
    fields: [{ name: 'totalCount', label: '单据总数', type: 'int', required: '聚合', source: 'orders', display: '千分位', rule: '实时统计' }],
    bizRules: ['BR-DASH-01：KPI 随当前权限范围实时重算。'],
    transitions: [],
    errorCodes: [],
    rbac: ['全岗位可见授权范围内指标。'],
    acList: ['切换 Scope 后驾驶舱指标同步重算，零前端报错。'],
  },
  blueprint: {
    title: '全链路业务流程图',
    summary: '展示端到端业务流转，点击节点跳转对应作业页面。',
    actions: [{ btn: '点击流程节点', trigger: 'onClick', guard: '校验目标页权限', result: '跳转并高亮右侧 PRD', error: '越权拦截提示' }],
    sevenStates: [{ state: '正常态', desc: '可交互 SVG 流程图' }],
    fields: [],
    bizRules: ['BR-BP-01：节点徽标实时反映真实数据条数。'],
    transitions: [],
    errorCodes: [],
    rbac: ['无权节点禁止穿透。'],
    acList: ['点击流程图核心节点能直接跳转到对应页面。'],
  },
  orders: {
    title: '业务单据台账',
    summary: '核心业务单据的检索、新建、状态流转与防连点校验。',
    actions: [{ btn: '提交核心单据', trigger: 'onClick', guard: '必填非空 + 状态机合法校验 + 防连点锁', result: '落库持久化并记录审计', error: '原地标红提示' }],
    sevenStates: [
      { state: '正常态', desc: '表格完整展示业务字段与操作列' },
      { state: '空态', desc: '提示新建首条单据或重置筛选' },
    ],
    fields: [{ name: 'id', label: '单据号', type: 'string', required: '必填', source: '系统生成', display: '等宽字体', rule: '唯一单号' }],
    bizRules: ['BR-ORD-01：写操作强制绑定防连点锁与幂等键。'],
    transitions: [{ from: 'pending', trigger: '审核通过', role: '管理员', to: 'approved', effect: '状态变更并记审计日志' }],
    errorCodes: [{ code: 'ERR_DUP_SUBMIT', msg: '请求处理中，请勿重复提交', handle: '按钮置灰锁定直到响应' }],
    rbac: ['运营成本字段脱敏为 ***。'],
    acList: ['提交并刷新（F5）后新增记录完整保留。'],
  },
};

export default function App() {
  const [currentSystem, setCurrentSystem] = useState(SYSTEMS[0].id);
  const [roleId, setRoleId] = useState(ROLES[0].id);
  const [activePage, setActivePage] = useState('dashboard');
  const [prdOpen, setPrdOpen] = useState(false);

  const curRole = useMemo(() => ROLES.find((r) => r.id === roleId) || ROLES[0], [roleId]);
  const visibleMenus = useMemo(
    () =>
      MENU_ITEMS.filter(
        (m) => m.systemId === currentSystem && (!curRole.allowedPages || curRole.allowedPages.includes('ALL') || curRole.allowedPages.includes(m.id)),
      ),
    [currentSystem, curRole],
  );

  return (
    <UseCaseInspectionProvider>
      <div className="h-screen flex flex-col bg-slate-50 text-slate-900 overflow-hidden">
        <header className="h-16 bg-white border-b border-slate-200 px-4 flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-blue-800 text-white flex items-center justify-center font-bold text-sm">ERP</div>
            <div>
              <div className="font-semibold text-sm text-slate-900">企业工作台</div>
              <div className="text-[11px] text-slate-500">工作区就绪</div>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {SYSTEMS.length > 1 && (
              <select
                aria-label="切换系统端"
                value={currentSystem}
                onChange={(e) => setCurrentSystem(e.target.value)}
                className="text-xs border border-blue-200 rounded-lg px-2 py-1.5 bg-blue-50 text-blue-800 font-semibold"
              >
                {SYSTEMS.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              onClick={() => setPrdOpen((v) => !v)}
              className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 hover:bg-slate-50 font-medium"
            >
              PRD 规格
            </button>
            <select
              aria-label="切换角色"
              value={roleId}
              onChange={(e) => setRoleId(e.target.value)}
              className="text-xs border border-slate-200 rounded-lg px-2 py-1.5 bg-white font-medium"
            >
              {ROLES.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </select>
          </div>
        </header>

        <div className="flex-1 flex min-h-0">
          <aside className="w-60 bg-white border-r border-slate-200 p-2 space-y-1 shrink-0 overflow-y-auto">
            {visibleMenus.map((m) => (
              <button
                key={m.id}
                type="button"
                data-nav-id={m.id}
                onClick={() => setActivePage(m.id)}
                className={`w-full text-left px-3 py-2 rounded-lg text-xs ${
                  activePage === m.id ? 'bg-blue-50 text-blue-800 font-semibold' : 'text-slate-700 hover:bg-slate-50'
                }`}
              >
                {m.label}
              </button>
            ))}
          </aside>

          <main className="flex-1 overflow-y-auto p-5 min-w-0">
            <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-4">
              <div className="flex items-center justify-between">
                <h1 className="text-base font-semibold text-slate-900">
                  {PRD_PAGE_SPECS[activePage]?.title || activePage}
                </h1>
                <UseCaseBadge
                  ucId="UC-001"
                  title="核心业务操作"
                  summary="执行状态机校验与持久化的业务主操作"
                  rules={['在 Spec-IR 中配置真实规则与防重锁']}
                />
              </div>
              <p className="text-xs text-slate-600">{PRD_PAGE_SPECS[activePage]?.summary}</p>
              <button
                type="button"
                data-uc-action="UC-001"
                className="rounded-lg bg-blue-700 px-4 py-2 text-xs font-medium text-white hover:bg-blue-800"
              >
                执行业务操作
              </button>
            </div>
          </main>

          <PrdDrawer
            open={prdOpen}
            onClose={() => setPrdOpen(false)}
            activePageId={activePage}
            pageSpecs={PRD_PAGE_SPECS}
            roles={ROLES}
            currentRoleId={roleId}
            onNavigate={(pid) => setActivePage(pid)}
          />
        </div>
      </div>
    </UseCaseInspectionProvider>
  );
}
