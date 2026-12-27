import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ErrorBoundary } from './components/ErrorBoundary';
import { UseCaseBadge, UseCaseInspectionProvider } from './components/UseCaseBadge';
import { PrdDrawer, type PrdPageSpec, type PrdRoleMeta } from './components/PrdDrawer';
import { ACCEPTED_RISKS, GENERATED_PAGE_SPECS } from './spec-generated';
import { FilterBar } from './components/FilterBar';
import { PaginationBar } from './components/PaginationBar';
import { BlueprintGalleryPage, type BlueprintDiagramItem } from './components/BlueprintGalleryPage';

interface SystemMeta {
  id: string;
  name: string;
}

const SYSTEMS: SystemMeta[] = [
  { id: 'admin', name: '业务运营工作台' },
];

const ROLES: PrdRoleMeta[] = [
  { id: 'admin', label: '业务管理员', scopeAccess: '全部数据', maskCost: false, allowedPages: ['ALL'], canCreate: true, canReview: true },
  { id: 'operator', label: '一线业务专员', scopeAccess: '仅本人负责数据', maskCost: true, allowedPages: ['dashboard', 'orders'], canCreate: true, canReview: false, ownerName: '林知夏' },
];

function makeSampleFlowSvg(title: string, nodes: [string, string, string, string], color: string): string {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 220" width="820" height="220" style="max-width:100%;height:auto;background:#fff;border-radius:10px;font-family:PingFang SC,sans-serif;"><rect x="0" y="0" width="820" height="220" rx="10" fill="#f8fafc" stroke="#e2e8f0"/><text x="36" y="42" fill="#0f172a" font-size="14" font-weight="700">${title}</text><rect x="36" y="84" width="150" height="52" rx="10" fill="#eff6ff" stroke="${color}" stroke-width="1.5"/><text x="111" y="114" text-anchor="middle" fill="#1e3a8a" font-size="12.5" font-weight="600">${nodes[0]}</text><line x1="186" y1="110" x2="244" y2="110" stroke="${color}" stroke-width="2"/><rect x="246" y="84" width="150" height="52" rx="10" fill="#f0fdf4" stroke="#16a34a" stroke-width="1.5"/><text x="321" y="114" text-anchor="middle" fill="#166534" font-size="12.5" font-weight="600">${nodes[1]}</text><line x1="396" y1="110" x2="454" y2="110" stroke="${color}" stroke-width="2"/><rect x="456" y="84" width="150" height="52" rx="10" fill="#fefce8" stroke="#ca8a04" stroke-width="1.5"/><text x="531" y="114" text-anchor="middle" fill="#854d0e" font-size="12.5" font-weight="600">${nodes[2]}</text><line x1="606" y1="110" x2="644" y2="110" stroke="${color}" stroke-width="2"/><rect x="646" y="84" width="138" height="52" rx="10" fill="#ecfdf5" stroke="#059669" stroke-width="1.5"/><text x="715" y="114" text-anchor="middle" fill="#065f46" font-size="12.5" font-weight="600">${nodes[3]}</text></svg>`;
}

const SAMPLE_DIAGRAMS: BlueprintDiagramItem[] = [
  { id: 'diag-00', label: '核心业务闭环流程图', desc: '展示核心业务从发起到完结的端到端闭环与异常回退路径。', svg: makeSampleFlowSvg('核心业务闭环流程图', ['1. 提交业务申请', '2. 复核与规则校验', '3. 执行与状态流转', '4. 完结归档'], '#3b82f6'), relatedPageId: 'dashboard', relatedPageLabel: '经营概览' },
  { id: 'diag-01', label: '业务功能树', desc: '展示全局业务模块与页面结构。', svg: makeSampleFlowSvg('业务功能树', ['一级：工作台', '二级：核心单据', '三级：列表/详情', '扩展：全景蓝图'], '#6366f1'), relatedPageId: 'dashboard', relatedPageLabel: '经营概览' },
  { id: 'diag-02', label: '跨角色泳道流程图', desc: '展示各角色协同节点与逆向补偿路径。', svg: makeSampleFlowSvg('跨角色泳道流程图', ['专员发起申请', '管理员初审', '系统记账回执', '异常退回重提'], '#0ea5e9'), relatedPageId: 'orders', relatedPageLabel: '核心单据列表' },
  { id: 'diag-03', label: '核心交互时序图', desc: '展示用户提交、服务校验、落库与回调的先后顺序。', svg: makeSampleFlowSvg('核心交互时序图', ['前端提交防重', '网关鉴权校验', '业务事务落库', '异步通知回调'], '#2563eb'), relatedPageId: 'orders', relatedPageLabel: '核心单据列表' },
  { id: 'diag-04', label: '系统数据流架构图', desc: '展示多端入口、业务服务、存储与外部协同边界。', svg: makeSampleFlowSvg('系统数据流架构图', ['Web/移动端入口', '核心业务服务层', '关系库与缓存', '外部系统集成'], '#0891b2') },
  { id: 'diag-05', label: '核心实体关系图', desc: '展示核心业务单据与明细主子表关系。', svg: makeSampleFlowSvg('核心实体关系图', ['组织与岗位主表', '核心业务主单', '单据明细子表', '审计与日志表'], '#059669') },
  { id: 'diag-06', label: '状态机流转图', desc: '展示单据正向推进与驳回/撤回逆向路径。', svg: makeSampleFlowSvg('状态机流转图', ['草稿态', '待审核态', '已生效终态', '已驳回可重提'], '#d97706') },
];

const STORAGE_KEY = 'PM_OS_REACT_STARTER_V1';

const PAGE_SPECS: Record<string, PrdPageSpec> = {
  dashboard: {
    title: '经营概览',
    summary: '汇总核心业务待办、实时经营指标与快捷办理入口。',
    actions: [
      {
        btn: '快速处理待办',
        trigger: '点击待办卡片',
        precondition: '当前登录角色拥有对应业务页面权限',
        result: '跳转至对应业务列表并自动筛选待处理单据',
        nextStep: '进入「核心单据列表」继续审核或办理',
        nextPageId: 'orders',
        errorDisplay: '您暂无该业务的访问权限，请联系管理员开通',
        solution: '切换有权限的岗位角色，或由系统管理员在角色权限中勾选该页面',
      },
    ],
    exceptions: [
      {
        scene: '指标统计服务短暂超时',
        display: '数据加载较慢，正在为您重试，可点击右上角刷新',
        solution: '点击页面刷新按钮重新拉取，已提交业务单据不受影响',
      },
    ],
    sevenStates: [
      { state: '正常有数据', desc: '顶部展示关键经营指标卡片，下方展示待办清单与快捷入口。' },
      { state: '加载中', desc: '卡片区显示平滑占位骨架，加载期间禁用重复刷新点击。' },
      { state: '无数据', desc: '首次使用时展示引导说明及「立即新建单据」主按钮。' },
      { state: '异常兜底', desc: '展示清晰中文原因与「重新加载」按钮，绝不暴露技术堆栈或英文错误码。' },
    ],
    fields: [
      { label: '待处理单据数', type: '整数', required: '展示项', source: '单据中心实时聚合', rule: '仅统计当前岗位数据范围内待审核的单据' },
    ],
    bizRules: [
      '所有经营指标均严格按照当前登录角色的组织与门店数据范围实时过滤。',
    ],
    rbac: ['业务管理员查看全量数据；一线专员仅查看本人负责范围数据。'],
    acList: ['点击指标或待办卡片可直接跳转至对应单据列表。'],
  },
  blueprint: {
    title: '全链路业务视图',
    summary: '集中展示业务功能树、泳道流程图、时序图、架构图、实体关系图与状态机流转图。',
    actions: [
      {
        btn: '切换视图标签',
        trigger: '点击顶部 7 类视图标签',
        precondition: '任意已登录岗位均可查阅',
        result: '切换并高清渲染对应的中文矢量图，支持缩放浏览',
        nextStep: '点击图上方快捷按钮跳转对应业务操作页',
        nextPageId: 'orders',
      },
    ],
    sevenStates: [
      { state: '正常有数据', desc: '默认展示核心业务闭环流程图矢量图，支持缩放与 7 类视图一键切换。' },
    ],
    bizRules: ['视图内容与主需求文档七类矢量图保持完全一致。'],
    acList: ['7 类核心视图均可清晰渲染并支持放大缩小与重置。'],
  },
  orders: {
    title: '核心单据列表',
    summary: '展示核心业务单据，支持多条件组合查询、一键重置、分页浏览及新建/流转操作。',
    actions: [
      {
        btn: '查询 / 重置',
        trigger: '点击筛选区「查询」或「重置」按钮',
        precondition: '可输入单号/名称关键词、选择状态或日期范围',
        result: '按所选条件即时过滤列表并重置回第 1 页；点击重置清空全部条件恢复全量列表',
        nextStep: '在结果列表中点击具体单据进行查看或审核',
      },
      {
        ucId: 'UC-001',
        btn: '提交主流程单据',
        trigger: '点击顶部「新建单据」并确认提交',
        precondition: '必填字段已填写完整且单据编号未重复',
        result: '生成新单据并写入列表，状态进入「待审核」',
        nextStep: '进入待审核队列等待复核人审批',
        errorDisplay: '单据正在提交中，请勿重复点击',
        solution: '等待当前提交完成并查看列表最新记录，避免重复建单',
      },
    ],
    exceptions: [
      {
        scene: '筛选条件组合无匹配结果',
        display: '未找到符合条件的单据，请调整筛选条件后重试',
        solution: '点击筛选区「重置」按钮恢复全部单据列表',
      },
    ],
    sevenStates: [
      { state: '正常有数据', desc: '顶部为标准筛选栏（关键词/状态/日期/查询/重置），中部为数据表格，底部为标准分页条。' },
      { state: '无数据', desc: '区分为「暂无任何单据」与「筛选无结果」，分别提供「新建单据」与「重置筛选」按钮。' },
    ],
    fields: [
      { label: '单据编号', type: '文本', required: '系统自动生成', source: '单据中心', rule: '全局唯一，不可重复' },
      { label: '单据名称', type: '文本', required: '必填', source: '人工录入', rule: '2~40 个中文或数字字符' },
      { label: '单据状态', type: '枚举', required: '必填', source: '状态流转引擎', rule: '支持待审核、已生效、已驳回' },
    ],
    bizRules: ['单据提交后自动防重提交，审核与制单必须满足岗位分离要求。'],
    transitions: [
      { from: '草稿', trigger: '提交审核', role: '一线业务专员', to: '待审核', effect: '锁定单据内容并通知审核人' },
      { from: '待审核', trigger: '审核通过', role: '业务管理员', to: '已生效', effect: '单据正式生效并记录审计日志' },
      { from: '待审核', trigger: '审核驳回', role: '业务管理员', to: '已驳回', effect: '退回发起人并保留驳回原因' },
    ],
    rbac: ['管理员可审核全量单据；一线专员仅可提交及查看本人单据。'],
    acList: ['支持按关键词与状态点击「查询」过滤并点击「重置」恢复；支持分页切换。'],
  },
};

const INITIAL_ROWS = [
  { id: 'DJ-20261201', name: '华东大区四季度会员权益升级单', owner: '林知夏', status: '待审核', date: '2026-12-12' },
  { id: 'DJ-20261202', name: '上海静安店新客首联关怀方案', owner: '周明远', status: '已生效', date: '2026-12-14' },
  { id: 'DJ-20261203', name: '杭州西湖店双十二复购活动单', owner: '林知夏', status: '已驳回', date: '2026-12-15' },
];

const ALL_NAV_ITEMS = [
  { id: 'dashboard', label: '经营概览' },
  { id: 'blueprint', label: '全链路业务视图' },
  { id: 'orders', label: '核心单据列表' },
];

export default function App() {
  const saved = useMemo<Record<string, any>>(() => {
    try {
      if (typeof window === 'undefined') return {};
      const raw = window.localStorage.getItem(STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : null;
      return parsed && typeof parsed === 'object' ? parsed : {};
    } catch {
      return {};
    }
  }, []);
  const [activeSystem, setActiveSystem] = useState<string>(SYSTEMS[0].id);
  const [activePage, setActivePage] = useState<string>(typeof saved.activePage === 'string' ? saved.activePage : 'dashboard');
  const [roleId, setRoleId] = useState<string>(ROLES.some((r) => r.id === saved.roleId) ? saved.roleId : ROLES[0].id);
  const [prdOpen, setPrdOpen] = useState<boolean>(false);
  const [toast, setToast] = useState<string | null>(null);
  const [activeUcId, setActiveUcId] = useState<string | null>(null);

  const [rows, setRows] = useState(Array.isArray(saved.rows) ? saved.rows : INITIAL_ROWS);
  const [nextSeq, setNextSeq] = useState<number>(typeof saved.nextSeq === 'number' ? saved.nextSeq : INITIAL_ROWS.length + 1);
  const [draftKeyword, setDraftKeyword] = useState('');
  const [draftStatus, setDraftStatus] = useState('');
  const [appliedKeyword, setAppliedKeyword] = useState('');
  const [appliedStatus, setAppliedStatus] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newName, setNewName] = useState('');
  const [newOwner, setNewOwner] = useState('');
  const [createError, setCreateError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const submitLock = useRef(false);
  const createTimer = useRef<number | null>(null);

  const currentRole = ROLES.find((r) => r.id === roleId) || ROLES[0];
  const navItems = useMemo(() => {
    const allowed = currentRole.allowedPages || [];
    if (allowed.includes('ALL')) return ALL_NAV_ITEMS;
    return ALL_NAV_ITEMS.filter((item) => allowed.includes(item.id));
  }, [roleId]);

  useEffect(() => {
    try {
      window.localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ activePage, roleId, rows, nextSeq }),
      );
    } catch {
      // ignore storage quota / privacy mode errors
    }
  }, [activePage, roleId, rows, nextSeq]);

  const navigateTo = (pageId: string) => {
    if (!navItems.some((item) => item.id === pageId)) {
      notify('当前角色无权访问该页面');
      return;
    }
    setActivePage(pageId);
  };

  useEffect(() => {
    if (!navItems.some((item) => item.id === activePage)) {
      setActivePage(navItems[0]?.id || 'dashboard');
      setPrdOpen(false);
    }
  }, [roleId, activePage, navItems]);

  useEffect(() => {
    return () => {
      if (createTimer.current) window.clearTimeout(createTimer.current);
    };
  }, []);

  const notify = (msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast(null), 3000);
  };

  const scopedRows = useMemo(() => {
    if (currentRole.scopeAccess?.includes('本人') && currentRole.ownerName) {
      return rows.filter((r) => r.owner === currentRole.ownerName);
    }
    return rows;
  }, [rows, roleId]);

  const filteredRows = useMemo(() => {
    return scopedRows.filter((r) => {
      const kwOk = !appliedKeyword || r.name.includes(appliedKeyword) || r.id.includes(appliedKeyword) || r.owner.includes(appliedKeyword);
      const stOk = !appliedStatus || r.status === appliedStatus;
      return kwOk && stOk;
    });
  }, [scopedRows, appliedKeyword, appliedStatus]);

  const totalPages = Math.max(1, Math.ceil(filteredRows.length / pageSize));
  const safePage = Math.min(page, totalPages);

  useEffect(() => {
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  const pagedRows = useMemo(() => {
    const start = (safePage - 1) * pageSize;
    return filteredRows.slice(start, start + pageSize);
  }, [filteredRows, safePage, pageSize]);

  const handleSearch = () => {
    setAppliedKeyword(draftKeyword.trim());
    setAppliedStatus(draftStatus);
    setPage(1);
  };

  const handleReset = () => {
    setDraftKeyword('');
    setDraftStatus('');
    setAppliedKeyword('');
    setAppliedStatus('');
    setPage(1);
  };

  const handleOpenCreate = () => {
    if (!currentRole.canCreate) {
      notify('当前角色无新建权限');
      return;
    }
    setShowCreateForm(true);
    setCreateError('');
    setNewName('');
    setNewOwner(currentRole.ownerName || '林知夏');
  };

  const handleCreate = (event?: React.FormEvent<HTMLFormElement>) => {
    event?.preventDefault();
    if (submitting || submitLock.current) return;
    const name = newName.trim();
    const isSelfScoped = Boolean(currentRole.scopeAccess?.includes('本人') && currentRole.ownerName);
    const owner = isSelfScoped ? String(currentRole.ownerName) : (newOwner || currentRole.ownerName || '林知夏').trim();
    if (name.length < 2 || name.length > 40) {
      setCreateError('单据名称需为 2~40 个字符，请修正后再提交');
      return;
    }
    if (rows.some((r) => r.name === name)) {
      setCreateError('已存在同名单据，请修改名称后再提交');
      return;
    }
    setCreateError('');
    submitLock.current = true;
    setSubmitting(true);
    const nextId = `DJ-202612${String(nextSeq).padStart(2, '0')}`;
    const createdAt = new Date().toISOString().slice(0, 10);
    createTimer.current = window.setTimeout(() => {
      setRows((prev) => [{ id: nextId, name, owner, status: '待审核', date: createdAt }, ...prev]);
      setNextSeq((n) => n + 1);
      setShowCreateForm(false);
      setNewName('');
      setSubmitting(false);
      submitLock.current = false;
      createTimer.current = null;
      notify('已提交新单据，当前状态为「待审核」，可前往列表查看审批进度');
    }, 300);
  };

  const ALLOWED_STATUS_NEXT: Record<string, string[]> = {
    待审核: ['已生效', '已驳回'],
    已驳回: ['待审核'],
    已生效: [],
  };

  const transitionRow = (id: string, nextStatus: string) => {
    const row = rows.find((r) => r.id === id);
    if (!row) return;
    if (!(ALLOWED_STATUS_NEXT[row.status] || []).includes(nextStatus)) {
      notify(`当前状态「${row.status}」不允许变更为「${nextStatus}」`);
      return;
    }
    if ((nextStatus === '已生效' || nextStatus === '已驳回') && !currentRole.canReview) {
      notify('当前角色无审核权限');
      return;
    }
    if (nextStatus === '待审核' && currentRole.id !== 'admin' && row.owner !== (currentRole.ownerName || '')) {
      notify('仅本人可重新提交被驳回的单据');
      return;
    }
    setRows((prev) => prev.map((r) => (r.id === id ? { ...r, status: nextStatus } : r)));
    notify(`单据 ${id} 状态已更新为「${nextStatus}」`);
  };

  const mergedPageSpecs = useMemo(() => {
    const merged: Record<string, PrdPageSpec> = { ...PAGE_SPECS };
    const generated = (GENERATED_PAGE_SPECS || {}) as Record<string, PrdPageSpec & { page_id?: string; pageId?: string }>;
    for (const [key, spec] of Object.entries(generated)) {
      if (!spec || typeof spec !== 'object') continue;
      const pageId = String(spec.page_id || spec.pageId || key);
      const prev = merged[pageId] || { title: pageId };
      const nextSpec: Record<string, any> = { ...prev };
      for (const [k, v] of Object.entries(spec)) {
        if (Array.isArray(v) && v.length === 0 && Array.isArray((prev as any)[k]) && (prev as any)[k].length > 0) continue;
        if ((v === '' || v == null) && (prev as any)[k]) continue;
        nextSpec[k] = v;
      }
      merged[pageId] = nextSpec as PrdPageSpec;
    }
    return merged;
  }, []);

  const currentPageTitle = mergedPageSpecs[activePage]?.title || '业务工作台';

  return (
    <ErrorBoundary>
      <UseCaseInspectionProvider>
      <div className="h-screen flex flex-col bg-[#F5F7FA] text-slate-900 overflow-hidden">
        <header className="h-14 px-5 bg-white border-b border-slate-200 flex items-center justify-between gap-4 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <span className="font-bold text-base text-slate-900 truncate">企业业务工作台</span>
            {SYSTEMS.length > 1 && (
              <select
                id="hdr-system-select"
                aria-label="切换业务系统"
                value={activeSystem}
                onChange={(e) => setActiveSystem(e.target.value)}
                className="px-2.5 py-1.5 text-xs font-medium rounded-lg border border-blue-200 bg-blue-50 text-blue-800"
              >
                {SYSTEMS.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            )}
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <select
              id="hdr-role-select"
              aria-label="切换岗位角色"
              value={roleId}
              onChange={(e) => setRoleId(e.target.value)}
              className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 bg-white text-slate-700"
            >
              {ROLES.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </select>
            <button
              id="btn-prd-toggle"
              type="button"
              onClick={() => setPrdOpen((v) => !v)}
              className={`px-3 py-1.5 text-xs font-medium rounded-lg border transition whitespace-nowrap ${
                prdOpen
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-white text-slate-700 border-slate-200 hover:border-blue-400 hover:text-blue-700'
              }`}
            >
              需求注释
            </button>
          </div>
        </header>

        <div className="flex-1 flex min-h-0 overflow-hidden">
          <aside className="w-52 bg-white border-r border-slate-200 p-3 flex flex-col gap-1 shrink-0 overflow-y-auto">
            {navItems.map((item) => (
              <button
                key={item.id}
                type="button"
                data-nav-id={item.id}
                onClick={() => navigateTo(item.id)}
                className={`w-full text-left px-3 py-2 rounded-lg text-xs font-medium transition ${
                  activePage === item.id
                    ? 'bg-blue-50 text-blue-700 font-semibold'
                    : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
                }`}
              >
                {item.label}
              </button>
            ))}
          </aside>

          <main className="flex-1 overflow-y-auto p-6 min-w-0">
            <div className="max-w-6xl mx-auto space-y-4">
              <div className="text-xs text-slate-400">
                工作台 / <span className="text-slate-700 font-medium">{currentPageTitle}</span>
              </div>

              {activePage === 'dashboard' && (
                <div className="space-y-4">
                  <div className="bg-white border border-slate-200/90 rounded-xl p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] flex items-center justify-between gap-4">
                    <div>
                      <h1 className="text-lg font-bold text-slate-900">经营概览</h1>
                      <p className="text-xs text-slate-500 mt-1">实时掌握待办单据与业务流转进度，点击卡片直达办理页面。</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => navigateTo('orders')}
                      className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium shadow-sm"
                    >
                      前往单据列表
                    </button>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <div className="bg-white border border-slate-200/90 rounded-xl p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
                      <div className="text-xs text-slate-500">单据总数</div>
                      <div className="text-2xl font-bold text-slate-900 mt-1.5">{scopedRows.length}</div>
                    </div>
                    <div className="bg-white border border-slate-200/90 rounded-xl p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
                      <div className="text-xs text-slate-500">待审核单据</div>
                      <div className="text-2xl font-bold text-amber-600 mt-1.5">{scopedRows.filter((r) => r.status === '待审核').length}</div>
                    </div>
                    <div className="bg-white border border-slate-200/90 rounded-xl p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
                      <div className="text-xs text-slate-500">已生效单据</div>
                      <div className="text-2xl font-bold text-emerald-600 mt-1.5">{scopedRows.filter((r) => r.status === '已生效').length}</div>
                    </div>
                  </div>
                </div>
              )}

              {activePage === 'blueprint' && (
                <BlueprintGalleryPage diagrams={SAMPLE_DIAGRAMS} onNavigate={navigateTo} />
              )}

              {activePage === 'orders' && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <h1 className="text-lg font-bold text-slate-900">核心单据列表</h1>
                      <p className="text-xs text-slate-500 mt-0.5">支持按单号、名称、状态组合查询与一键重置。</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <UseCaseBadge
                        ucId="UC-001"
                        title="提交主流程单据"
                        summary="新建并提交业务单据进入待审核状态"
                        rules={['防重提交与角色权限校验']}
                        preconditions={['已登录并拥有建单权限']}
                        onInspect={() => {
                          setActiveUcId('UC-001');
                          setPrdOpen(true);
                        }}
                      />
                      <button
                        type="button"
                        data-uc-action="UC-001"
                        onClick={handleOpenCreate}
                        disabled={!currentRole.canCreate}
                        className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed text-white text-xs font-medium shadow-sm"
                      >
                        新建单据
                      </button>
                    </div>
                  </div>

                  {createError && (
                    <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                      {createError}
                    </div>
                  )}
                  {showCreateForm && (
                    <form onSubmit={handleCreate} className="rounded-xl border border-blue-200 bg-white p-4 space-y-3">
                      <div className="text-sm font-semibold text-slate-800">新建业务单据（真实表单校验）</div>
                      <label className="block text-xs text-slate-600">
                        单据名称
                        <input
                          id="create-name-field"
                          aria-label="单据名称"
                          value={newName}
                          onChange={(e) => setNewName(e.target.value)}
                          maxLength={40}
                          placeholder="请输入 2~40 个字符的业务单据名称"
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                        />
                      </label>
                      <label className="block text-xs text-slate-600">
                        发起人
                        <input
                          id="create-owner-field"
                          aria-label="发起人"
                          value={currentRole.scopeAccess?.includes('本人') && currentRole.ownerName ? currentRole.ownerName : newOwner}
                          readOnly={Boolean(currentRole.scopeAccess?.includes('本人') && currentRole.ownerName)}
                          onChange={(e) => setNewOwner(e.target.value)}
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs read-only:bg-slate-50"
                        />
                      </label>
                      <div className="flex items-center gap-2">
                        <button type="submit" disabled={submitting} className="px-3 py-2 rounded-lg bg-blue-600 text-white text-xs disabled:opacity-50">
                          {submitting ? '提交中…' : '确认提交'}
                        </button>
                        <button type="button" disabled={submitting} onClick={() => { setShowCreateForm(false); setCreateError(''); }} className="px-3 py-2 rounded-lg border border-slate-200 text-xs text-slate-600">
                          取消
                        </button>
                      </div>
                    </form>
                  )}

                  <FilterBar
                    keyword={draftKeyword}
                    keywordPlaceholder="搜索单据编号、名称或发起人"
                    onKeywordChange={setDraftKeyword}
                    selects={[
                      {
                        key: 'status',
                        label: '单据状态',
                        value: draftStatus,
                        onChange: setDraftStatus,
                        options: [
                          { label: '全部状态', value: '' },
                          { label: '待审核', value: '待审核' },
                          { label: '已生效', value: '已生效' },
                          { label: '已驳回', value: '已驳回' },
                        ],
                      },
                    ]}
                    onSearch={handleSearch}
                    onReset={handleReset}
                    totalCount={filteredRows.length}
                  />

                  <div className="bg-white border border-slate-200/90 rounded-xl shadow-[0_1px_2px_rgba(15,23,42,0.03)] overflow-hidden">
                    <table className="w-full text-xs">
                      <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                        <tr>
                          <th className="px-4 py-3 text-left font-medium">单据编号</th>
                          <th className="px-4 py-3 text-left font-medium">单据名称</th>
                          <th className="px-4 py-3 text-left font-medium">发起人</th>
                          <th className="px-4 py-3 text-left font-medium">创建日期</th>
                          <th className="px-4 py-3 text-left font-medium">当前状态</th>
                          <th className="px-4 py-3 text-left font-medium">操作</th>
                        </tr>
                      </thead>
                      <tbody>
                        {pagedRows.length ? (
                          pagedRows.map((r) => (
                            <tr key={r.id} className="border-t border-slate-100 hover:bg-slate-50/60">
                              <td className="px-4 py-3 font-medium text-blue-700">{r.id}</td>
                              <td className="px-4 py-3 text-slate-900">{r.name}</td>
                              <td className="px-4 py-3 text-slate-600">{currentRole.maskCost ? `${r.owner.slice(0, 1)}**` : r.owner}</td>
                              <td className="px-4 py-3 text-slate-500">{r.date}</td>
                              <td className="px-4 py-3">
                                <span
                                  className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
                                    r.status === '已生效'
                                      ? 'bg-emerald-50 text-emerald-700'
                                      : r.status === '已驳回'
                                        ? 'bg-rose-50 text-rose-700'
                                        : 'bg-amber-50 text-amber-700'
                                  }`}
                                >
                                  {r.status}
                                </span>
                              </td>
                              <td className="px-4 py-3">
                                <div className="flex items-center gap-1.5">
                                  {currentRole.canReview && r.status === '待审核' && (
                                    <>
                                      <button type="button" onClick={() => transitionRow(r.id, '已生效')} className="rounded border border-emerald-200 bg-emerald-50 px-2 py-1 text-[11px] text-emerald-700">审核通过</button>
                                      <button type="button" onClick={() => transitionRow(r.id, '已驳回')} className="rounded border border-rose-200 bg-rose-50 px-2 py-1 text-[11px] text-rose-700">审核驳回</button>
                                    </>
                                  )}
                                  {r.status === '已驳回' && (currentRole.id === 'admin' || r.owner === currentRole.ownerName) && (
                                    <button type="button" onClick={() => transitionRow(r.id, '待审核')} className="rounded border border-blue-200 bg-blue-50 px-2 py-1 text-[11px] text-blue-700">重新提交</button>
                                  )}
                                  {r.status === '已生效' && <span className="text-[11px] text-slate-400">已闭环</span>}
                                </div>
                              </td>
                            </tr>
                          ))
                        ) : (
                          <tr>
                            <td colSpan={6} className="px-4 py-10 text-center text-slate-400">
                              未找到符合条件的单据，可点击「重置」查看全部记录
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                    <PaginationBar
                      total={filteredRows.length}
                      page={safePage}
                      pageSize={pageSize}
                      onPageChange={setPage}
                      onPageSizeChange={(sz) => {
                        setPageSize(sz);
                        setPage(1);
                      }}
                    />
                  </div>
                </div>
              )}
            </div>
          </main>

          <PrdDrawer
            open={prdOpen}
            onClose={() => setPrdOpen(false)}
            activePageId={activePage}
            pageSpecs={mergedPageSpecs}
            acceptedRisks={ACCEPTED_RISKS}
            roles={ROLES}
            currentRoleId={roleId}
            activeUcId={activeUcId}
            projectTitle="企业业务工作台"
            onNavigate={navigateTo}
          />
        </div>

        {toast && (
          <div className="fixed top-4 right-5 z-50 px-4 py-2.5 rounded-xl bg-slate-900 text-white text-xs shadow-lg">
            {toast}
          </div>
        )}
      </div>
      </UseCaseInspectionProvider>
    </ErrorBoundary>
  );
}
