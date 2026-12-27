import React, { useState, useEffect } from 'react';

export interface PrdActionItem {
  ucId?: string;
  btn: string;
  trigger?: string;
  precondition?: string;
  guard?: string;
  result: string;
  postcondition?: string;
  nextStep?: string;
  nextPageId?: string;
  downstreamEffect?: string;
  interactionNotes?: string;
  errorDisplay?: string;
  solution?: string;
  error?: string;
}

export interface PrdFieldItem {
  name?: string;
  label: string;
  type: string;
  required: string;
  source?: string;
  display?: string;
  rule: string;
}

export interface PrdTransitionItem {
  from: string;
  trigger: string;
  role?: string;
  guard?: string;
  to: string;
  effect?: string;
}

export interface PrdExceptionItem {
  scene: string;
  display: string;
  solution: string;
}

export interface PrdErrorItem {
  code?: string;
  scene?: string;
  msg: string;
  handle: string;
}

export interface PrdButtonMatrixItem {
  btn?: string;
  roles?: string;
  state?: string;
  tx_effect?: string;
  rollback?: string;
}

export interface PrdPageSpec {
  title: string;
  parentPage?: string;
  contextType?: string;
  entryFrom?: string[];
  summary?: string;
  defaultState?: string;
  queryRules?: Record<string, unknown>;
  ioSpec?: { import?: string; export?: string };
  buttonMatrix?: PrdButtonMatrixItem[];
  testCases?: string[];
  actions?: PrdActionItem[];
  exceptions?: PrdExceptionItem[];
  sevenStates?: { state: string; desc: string }[];
  fields?: PrdFieldItem[];
  bizRules?: string[];
  transitions?: PrdTransitionItem[];
  errorCodes?: PrdErrorItem[];
  rbac?: string[];
  acList?: string[];
}

export interface PrdRoleMeta {
  id: string;
  label: string;
  scopeAccess?: string;
  maskCost?: boolean;
  allowedPages?: string[];
  canCreate?: boolean;
  canReview?: boolean;
  ownerName?: string;
}

export interface PrdAcceptedRiskItem {
  id?: string;
  scene: string;
  userDecision: string;
  risk: string;
  suggestion: string;
  uiTarget?: string;
}

export interface PrdDrawerProps {
  open: boolean;
  onClose: () => void;
  activePageId: string;
  pageSpecs: Record<string, PrdPageSpec>;
  roles?: PrdRoleMeta[];
  currentRoleId?: string;
  activeUcId?: string | null;
  projectTitle?: string;
  acceptedRisks?: PrdAcceptedRiskItem[];
  onNavigate?: (pageId: string) => void;
}

type PrdTabKey = 'page' | 'fields' | 'biz' | 'rbac';

const QUERY_RULE_LABELS: Record<string, string> = {
  filters: '筛选项',
  keyword_fields: '关键词搜索字段',
  keywordFields: '关键词搜索字段',
  default_sort: '默认排序',
  defaultSort: '默认排序',
  pagination: '分页规格',
};

function formatQueryRuleEntries(queryRules?: Record<string, unknown>): Array<{ label: string; text: string }> {
  if (!queryRules || typeof queryRules !== 'object') return [];
  return Object.entries(queryRules)
    .map(([k, v]) => {
      const label = QUERY_RULE_LABELS[k] || (/^[a-z0-9_]+$/i.test(k) ? '' : k);
      if (!label) return null;
      const text = Array.isArray(v) ? v.filter(Boolean).map(String).join('、') : String(v ?? '').trim();
      return text ? { label, text } : null;
    })
    .filter((item): item is { label: string; text: string } => Boolean(item));
}

export const PrdDrawer: React.FC<PrdDrawerProps> = ({
  open,
  onClose,
  activePageId,
  pageSpecs,
  roles = [],
  currentRoleId = '',
  activeUcId = null,
  projectTitle = '企业级原型',
  acceptedRisks = [],
  onNavigate,
}) => {
  const [tab, setTab] = useState<PrdTabKey>('page');
  const [wide, setWide] = useState(false);
  const [checks, setChecks] = useState<Record<string, boolean>>(() => {
    try {
      const raw = localStorage.getItem('PM_OS_PRD_AC_CHECKS');
      return raw ? JSON.parse(raw) : {};
    } catch {
      return {};
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem('PM_OS_PRD_AC_CHECKS', JSON.stringify(checks));
    } catch {
      // ignore storage quota error
    }
  }, [checks]);

  useEffect(() => {
    if (!open || !activeUcId) return;
    setTab('page');
    const timer = window.setTimeout(() => {
      const el = document.getElementById(`prd-action-${activeUcId}`);
      if (el && typeof el.scrollIntoView === 'function') {
        el.scrollIntoView({ block: 'center', behavior: 'smooth' });
      }
    }, 60);
    return () => window.clearTimeout(timer);
  }, [activeUcId, activePageId, open]);

  if (!open) return null;

  const spec: PrdPageSpec = pageSpecs[activePageId] || { title: '当前业务页面' };
  const acItems = [
    ...(spec.acList || []),
    '切换至无权岗位角色时自动裁剪无权菜单与操作按钮，不出现越权展示。',
  ];
  const passedCount = acItems.filter((_, idx) => checks[`${activePageId}:${idx}`]).length;

  const mergedExceptions: PrdExceptionItem[] = [
    ...(spec.exceptions || []),
    ...((spec.errorCodes || []).map((e) => ({
      scene: e.scene || '业务规则拦截',
      display: e.msg,
      solution: e.handle,
    }))),
  ];

  const pageRisks = (acceptedRisks || []).filter(
    (rk) => !rk.uiTarget || rk.uiTarget === '全局' || rk.uiTarget === activePageId,
  );

  const handleExportMd = () => {
    const mdCell = (v: unknown) => String(v ?? '-').replace(/\|/g, '\\|').replace(/\r?\n/g, ' ');
    const mdSections = Object.entries(pageSpecs)
      .map(([, sp]) => {
        const aRows = (sp.actions || [])
          .map(
            (a) =>
              `| ${mdCell(a.btn)} | ${mdCell(a.precondition || a.guard || '-')} | ${mdCell(a.postcondition || a.result)} | ${mdCell(a.nextStep || '留在当前页刷新状态')} | ${mdCell(a.downstreamEffect || '-')} | ${mdCell(a.errorDisplay || a.error || '-')} | ${mdCell(a.solution || '-')} |`,
          )
          .join('\n');
        const exList = [
          ...(sp.exceptions || []),
          ...((sp.errorCodes || []).map((e) => ({ scene: e.scene || '业务规则拦截', display: e.msg, solution: e.handle }))),
        ];
        const exRows = exList
          .map((ex) => `| ${mdCell(ex.scene)} | ${mdCell(ex.display)} | ${mdCell(ex.solution)} |`)
          .join('\n');
        const fRows = (sp.fields || [])
          .map((f) => `| ${mdCell(f.label)} | ${mdCell(f.type)} | ${mdCell(f.required)} | ${mdCell(f.source || '-')} | ${mdCell(f.display || '-')} | ${mdCell(f.rule)} |`)
          .join('\n');
        const tRows = (sp.transitions || [])
          .map((t) => `| ${mdCell(t.from)} | ${mdCell(t.trigger)} | ${mdCell(t.role || '-')} | ${mdCell(t.to)} | ${mdCell(t.effect || t.guard || '-')} |`)
          .join('\n');
        return `## ${sp.title}\n${sp.summary ? `\n> ${sp.summary}\n` : ''}${sp.defaultState ? `\n- **默认展示与口径**：${sp.defaultState}\n` : ''}\n### 1. 操作流转（前置条件 / 后置结果 / 下一步去哪）\n${
          aRows ? `| 按钮/入口 | 前置条件 | 后置结果 | 下一步去哪 | 联动影响 | 异常提示 | 解决方案 |\n| :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n${aRows}\n` : '- 无\n'
        }${exRows ? `\n### 2. 异常与边界处理方案\n| 异常场景 | 页面提示 | 解决方案 |\n| :--- | :--- | :--- |\n${exRows}\n` : ''}\n### 3. 页面状态兜底\n${
          (sp.sevenStates || []).map((s) => `- **${s.state}**：${s.desc}`).join('\n') || '- 无'
        }\n\n### 4. 字段数据字典\n| 字段名称 | 类型 | 必填 | 来源 | 展示口径 | 校验规则 |\n| :--- | :--- | :--- | :--- | :--- | :--- |\n${fRows}\n\n### 5. 核心业务规则与状态流转\n${
          (sp.bizRules || []).map((b) => `- ${b}`).join('\n') || '- 无'
        }\n${tRows ? `\n| 原状态 | 触发动作 | 操作岗位 | 目标状态 | 后置结果 |\n| :--- | :--- | :--- | :--- | :--- |\n${tRows}\n` : ''}\n### 6. 权限与验收标准\n${(sp.rbac || []).map((r) => `- ${r}`).join('\n')}\n${(sp.acList || []).map((a) => `- [ ] ${a}`).join('\n')}\n`;
      })
      .join('\n---\n\n');
    const riskMd = (acceptedRisks || []).length
      ? `\n---\n\n## 业务风险提示与后续建议\n${acceptedRisks.map((rk) => `- **${rk.scene || rk.id}**：${rk.userDecision || '-'}（潜在风险：${rk.risk || '-'}；建议：${rk.suggestion || '-'}）`).join('\n')}\n`
      : '';
    const blob = new Blob([`# ${projectTitle} — 完整页面需求注释\n\n${mdSections}${riskMd}`], {
      type: 'text/markdown;charset=utf-8;',
    });
    const a = document.createElement('a');
    const url = URL.createObjectURL(blob);
    a.href = url;
    a.download = `${projectTitle}-页面需求注释.md`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <aside
      id="prd-drawer"
      className="flex flex-col border-l border-slate-200 bg-white shrink-0 z-30 shadow-sm"
      style={{ width: wide ? '680px' : '440px' }}
    >
      <div className="px-4 py-3 bg-white border-b border-slate-200 text-slate-900 flex items-center justify-between gap-2 shrink-0">
        <div className="min-w-0">
          <div className="font-semibold text-sm text-slate-900 truncate">需求注释</div>
          <div className="text-[11px] text-slate-500 truncate">
            随当前页面自动切换 · 产品语言说明（前后置条件、联动影响与异常方案）
          </div>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <button
            id="btn-prd-wide"
            type="button"
            onClick={() => setWide((w) => !w)}
            className="px-2.5 py-1 text-[11px] rounded bg-slate-50 border border-slate-200 text-slate-700 hover:bg-slate-100 whitespace-nowrap"
          >
            {wide ? '窄屏' : '宽屏'}
          </button>
          <button
            id="btn-export-prd-md"
            type="button"
            onClick={handleExportMd}
            className="px-2.5 py-1 text-[11px] rounded bg-blue-600 hover:bg-blue-700 text-white whitespace-nowrap"
          >
            导出文档
          </button>
          <button
            id="btn-close-prd"
            type="button"
            onClick={onClose}
            aria-label="关闭需求抽屉"
            className="p-1 rounded hover:bg-slate-100 text-slate-500 hover:text-slate-800"
          >
            ✕
          </button>
        </div>
      </div>

      <div id="prd-drawer-tabs" className="px-3 pt-2 border-b border-slate-200 flex items-center gap-1 bg-slate-50/80 text-xs shrink-0">
        {(
          [
            ['page', '1.页面与流转'],
            ['fields', '2.字段字典'],
            ['biz', '3.规则与状态'],
            ...(roles.length > 1 || (spec.acList && spec.acList.length > 0) ? ([['rbac', '4.权限与验收']] as [PrdTabKey, string][]) : []),
          ] as [PrdTabKey, string][]
        ).map(([k, label]) => (
          <button
            key={k}
            type="button"
            onClick={() => setTab(k)}
            className={`px-2.5 py-1.5 rounded-t border-b-2 transition ${
              tab === k
                ? 'border-blue-600 text-blue-700 font-semibold bg-white'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <div id="prd-drawer-body" className="flex-1 overflow-y-auto p-4 space-y-3.5 text-xs min-h-0">
        <div className="p-3 rounded-lg bg-blue-50/70 border border-blue-200">
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-blue-900">当前页面：{spec.title}</span>
            {onNavigate && (
              <button
                type="button"
                onClick={() => onNavigate('blueprint')}
                className="text-[11px] text-blue-700 hover:underline shrink-0"
              >
                查看全景视图 →
              </button>
            )}
          </div>
          {spec.summary && <div className="text-[11px] text-slate-600 mt-1 leading-relaxed">{spec.summary}</div>}
          {spec.defaultState && (
            <div className="text-[11px] text-blue-800 mt-1 leading-relaxed">
              <b>默认态：</b>{spec.defaultState}
            </div>
          )}
          {formatQueryRuleEntries(spec.queryRules).length > 0 && (
            <div className="mt-1.5 pt-1.5 border-t border-blue-100 text-[10.5px] text-slate-600 space-y-0.5">
              {formatQueryRuleEntries(spec.queryRules).map((item) => (
                <div key={item.label}><b>{item.label}：</b>{item.text}</div>
              ))}
            </div>
          )}
          {spec.ioSpec && (spec.ioSpec.import || spec.ioSpec.export) && (
            <div className="mt-1.5 pt-1.5 border-t border-blue-100 text-[10.5px] text-slate-600 space-y-0.5">
              {spec.ioSpec.import && <div><b>导入：</b>{spec.ioSpec.import}</div>}
              {spec.ioSpec.export && <div><b>导出：</b>{spec.ioSpec.export}</div>}
            </div>
          )}
          {spec.buttonMatrix && spec.buttonMatrix.length > 0 && (
            <div className="mt-1.5 pt-1.5 border-t border-blue-100 text-[10.5px] text-slate-600 space-y-0.5">
              <div className="font-semibold text-blue-800">按钮跨表事务：</div>
              {spec.buttonMatrix.map((bm, i) => (
                <div key={i}>• <b>{bm.btn || '-'}</b>：{bm.tx_effect || '-'}{bm.rollback ? `（回滚：${bm.rollback}）` : ''}</div>
              ))}
            </div>
          )}
          {spec.testCases && spec.testCases.length > 0 && (
            <div className="mt-1.5 pt-1.5 border-t border-blue-100 text-[10.5px] text-emerald-700 space-y-0.5">
              <div className="font-semibold">关键边界用例：</div>
              {spec.testCases.map((tc, i) => (
                <div key={i}>• {tc}</div>
              ))}
            </div>
          )}
        </div>

        {pageRisks.length > 0 && (
          <div className="p-3 rounded-lg bg-amber-50 border border-amber-300 space-y-1.5 text-[11px]">
            <div className="font-semibold text-amber-900">⚠️ 业务风险提示与后续优化建议（{pageRisks.length} 项）</div>
            {pageRisks.map((rk, idx) => (
              <div key={rk.id || idx} className="pt-1 border-t border-amber-200/70 first:border-t-0 first:pt-0 space-y-0.5">
                <div className="font-medium text-amber-950">{rk.scene}：{rk.userDecision}</div>
                <div className="text-rose-700">风险说明：{rk.risk}</div>
                <div className="text-slate-700">建议方案：{rk.suggestion}</div>
              </div>
            ))}
          </div>
        )}

        {tab === 'page' && (
          <div className="space-y-3.5">
            {!!spec.actions?.length && (
              <div className="space-y-2">
                <div className="font-semibold text-slate-800">1.1 操作流转（前置条件 → 后置结果 → 下一步去哪）</div>
                {spec.actions.map((a, idx) => (
                  <div
                    key={idx}
                    id={a.ucId ? `prd-action-${a.ucId}` : undefined}
                    data-active-uc={a.ucId || undefined}
                    className={`p-2.5 rounded-lg border space-y-1.5 ${
                      activeUcId && a.ucId === activeUcId
                        ? 'border-blue-500 bg-blue-50 ring-2 ring-blue-200'
                        : 'border-slate-200 bg-white'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-blue-800">{a.btn}</span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">{a.trigger}</span>
                    </div>
                    <div className="text-[11px] text-slate-700">
                      <span className="font-semibold text-slate-800">前置条件：</span>
                      {a.precondition || a.guard || '满足当前角色权限及页面数据状态要求'}
                    </div>
                    <div className="text-[11px] text-slate-700">
                      <span className="font-semibold text-slate-800">后置结果：</span>
                      {a.postcondition || a.result}
                    </div>
                    <div className="text-[11px] text-emerald-800 bg-emerald-50/70 px-2 py-1 rounded flex items-center justify-between gap-2">
                      <span>
                        <strong>下一步去哪：</strong>
                        {a.nextStep || '刷新当前列表状态并停留在当前页面'}
                      </span>
                      {a.nextPageId && onNavigate && (
                        <button
                          type="button"
                          onClick={() => onNavigate(a.nextPageId!)}
                          className="text-blue-700 font-medium hover:underline shrink-0"
                        >
                          前往该页 →
                        </button>
                      )}
                    </div>
                    {a.downstreamEffect && (
                      <div className="text-[11px] text-emerald-800 bg-emerald-50/70 px-2 py-1 rounded">
                        <strong>联动影响：</strong>
                        {a.downstreamEffect}
                      </div>
                    )}
                    {a.interactionNotes && (
                      <div className="text-[11px] text-slate-600">
                        <strong>交互细节：</strong>
                        {a.interactionNotes}
                      </div>
                    )}
                    {(a.errorDisplay || a.error || a.solution) && (
                      <div className="text-[11px] text-rose-800 bg-rose-50/70 px-2 py-1.5 rounded space-y-0.5">
                        <div>
                          <strong>异常提示：</strong>
                          {a.errorDisplay || a.error}
                        </div>
                        {a.solution && (
                          <div className="text-slate-700">
                            <strong>如何解决：</strong>
                            {a.solution}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            {!!mergedExceptions.length && (
              <div className="space-y-1.5">
                <div className="font-semibold text-slate-800">1.2 异常与边界处理方案</div>
                {mergedExceptions.map((ex, idx) => (
                  <div key={idx} className="p-2.5 rounded-lg bg-amber-50/60 border border-amber-200 text-[11px] space-y-1">
                    <div className="font-semibold text-amber-900">异常场景：{ex.scene}</div>
                    <div className="text-rose-700">页面显示：{ex.display}</div>
                    <div className="text-slate-700">解决方案：{ex.solution}</div>
                  </div>
                ))}
              </div>
            )}

            {!!spec.sevenStates?.length && (
              <div className="space-y-1.5">
                <div className="font-semibold text-slate-800">1.3 页面状态兜底说明</div>
                {spec.sevenStates.map((s, idx) => (
                  <div key={idx} className="p-2 rounded bg-slate-50 border border-slate-200 text-[11px]">
                    <strong className="text-slate-800">{s.state}：</strong>
                    {s.desc}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {tab === 'fields' && (
          <div>
            <div className="font-semibold text-slate-800 mb-2">
              2.1 页面字段说明（共 {spec.fields?.length || 0} 项）
            </div>
            {spec.fields?.length ? (
              <div className="overflow-x-auto border border-slate-200 rounded-lg">
                <table className="w-full text-[11px] min-w-[420px]">
                  <thead className="bg-slate-50 text-slate-600">
                    <tr>
                      <th className="p-2 text-left">字段名称</th>
                      <th className="p-2 text-left">类型与必填</th>
                      <th className="p-2 text-left">数据来源</th>
                      <th className="p-2 text-left">展示与校验规则</th>
                    </tr>
                  </thead>
                  <tbody>
                    {spec.fields.map((f, idx) => (
                      <tr key={idx} className="border-t border-slate-100">
                        <td className="p-2 font-medium text-slate-900 whitespace-nowrap">{f.label}</td>
                        <td className="p-2 whitespace-nowrap text-slate-700">
                          {f.type}
                          <div className="text-slate-500">{f.required}</div>
                        </td>
                        <td className="p-2 text-slate-600 whitespace-nowrap">{f.source || '用户输入'}</td>
                        <td className="p-2 text-slate-700">
                          {f.display && <div className="text-[10px] text-blue-700 mb-0.5">{f.display}</div>}
                          {f.rule}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="text-slate-400">暂无字段说明</div>
            )}
          </div>
        )}

        {tab === 'biz' && (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-slate-800">3.1 核心业务规则</span>
              {onNavigate && (
                <button
                  type="button"
                  onClick={() => onNavigate('blueprint')}
                  className="text-[11px] text-blue-700 hover:underline"
                >
                  查看全景视图 →
                </button>
              )}
            </div>
            {(spec.bizRules || []).map((x, idx) => (
              <div key={idx} className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 leading-relaxed text-slate-700">
                {x}
              </div>
            ))}
            {!!spec.transitions?.length && (
              <div className="space-y-1.5">
                <div className="font-semibold text-slate-800">3.2 状态流转规则</div>
                <div className="overflow-x-auto border border-slate-200 rounded-lg">
                  <table className="w-full text-[11px] min-w-[380px]">
                    <thead className="bg-slate-50 text-slate-600">
                      <tr>
                        <th className="p-2 text-left">状态流转</th>
                        <th className="p-2 text-left">触发动作与岗位</th>
                        <th className="p-2 text-left">流转后结果</th>
                      </tr>
                    </thead>
                    <tbody>
                      {spec.transitions.map((t, idx) => (
                        <tr key={idx} className="border-t border-slate-100">
                          <td className="p-2 whitespace-nowrap text-slate-800">
                            {t.from} → <strong className="text-blue-700">{t.to}</strong>
                          </td>
                          <td className="p-2">
                            {t.trigger}
                            {t.role && <div className="text-[10px] text-slate-500">{t.role}</div>}
                          </td>
                          <td className="p-2 text-slate-700">{t.effect || t.guard || '-'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {tab === 'rbac' && (
          <div className="space-y-3">
            {roles.length > 0 && (
              <>
                <div className="font-semibold text-slate-800">4.1 四维权限控制矩阵</div>
                <div className="overflow-x-auto border border-slate-200 rounded-lg">
                  <table className="w-full text-[11px] min-w-[360px]">
                    <thead className="bg-slate-50 text-slate-600">
                      <tr>
                        <th className="p-2 text-left">岗位角色</th>
                        <th className="p-2 text-left">菜单准入</th>
                        <th className="p-2 text-left">数据范围</th>
                        <th className="p-2 text-left">敏感信息</th>
                      </tr>
                    </thead>
                    <tbody>
                      {roles.map((r) => {
                        const visible = !r.allowedPages || r.allowedPages.includes('ALL') || r.allowedPages.includes(activePageId);
                        const isCur = r.id === currentRoleId;
                        return (
                          <tr key={r.id} className={`border-t border-slate-100 ${isCur ? 'bg-blue-50/70 font-medium' : ''}`}>
                            <td className="p-2 whitespace-nowrap">
                              {r.label}
                              {isCur && <span className="ml-1 text-[10px] text-blue-700">（当前）</span>}
                            </td>
                            <td className="p-2 whitespace-nowrap">
                              {visible ? <span className="text-emerald-700 font-semibold">✓ 可见</span> : <span className="text-slate-400">✗ 不可见</span>}
                            </td>
                            <td className="p-2 text-[11px] text-slate-700">{r.scopeAccess || '全部数据'}</td>
                            <td className="p-2 whitespace-nowrap">{r.maskCost ? '脱敏隐藏' : '明文可见'}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            {(spec.rbac || []).map((x, idx) => (
              <div key={idx} className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 leading-relaxed text-slate-700">
                {x}
              </div>
            ))}
            <div className="flex items-center justify-between pt-1">
              <span className="font-semibold text-slate-800">4.2 验收标准清单</span>
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-medium">
                已勾选 {passedCount}/{acItems.length}
              </span>
            </div>
            {acItems.map((ac, idx) => {
              const key = `${activePageId}:${idx}`;
              return (
                <label
                  key={key}
                  className="flex items-start gap-2 p-2.5 rounded-lg bg-emerald-50/40 border border-emerald-200 text-[11px] cursor-pointer"
                >
                  <input
                    type="checkbox"
                    checked={Boolean(checks[key])}
                    onChange={(e) => setChecks((prev) => ({ ...prev, [key]: e.target.checked }))}
                    className="mt-0.5 rounded border-slate-300"
                  />
                  <span>{ac}</span>
                </label>
              );
            })}
          </div>
        )}
      </div>
    </aside>
  );
};
