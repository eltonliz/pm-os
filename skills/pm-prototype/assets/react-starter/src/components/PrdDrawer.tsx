import React, { useState, useEffect } from 'react';

export interface PrdActionItem {
  btn: string;
  trigger: string;
  guard: string;
  result: string;
  error?: string;
}

export interface PrdFieldItem {
  name: string;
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

export interface PrdErrorItem {
  code: string;
  msg: string;
  handle: string;
}

export interface PrdPageSpec {
  title: string;
  summary?: string;
  actions?: PrdActionItem[];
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
  onNavigate?: (pageId: string) => void;
}

type PrdTabKey = 'page' | 'fields' | 'biz' | 'rbac';

export const PrdDrawer: React.FC<PrdDrawerProps> = ({
  open,
  onClose,
  activePageId,
  pageSpecs,
  roles = [],
  currentRoleId = '',
  activeUcId = null,
  projectTitle = '企业级原型',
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

  if (!open) return null;

  const spec: PrdPageSpec = pageSpecs[activePageId] || { title: activePageId };
  const acItems = [
    ...(spec.acList || []),
    '切至无权角色时自动裁剪菜单与接口动作，绝不越权留存。',
  ];
  const passedCount = acItems.filter((_, idx) => checks[`${activePageId}:${idx}`]).length;

  const handleExportMd = () => {
    const mdSections = Object.entries(pageSpecs)
      .map(([pid, sp]) => {
        const aRows = (sp.actions || [])
          .map((a) => `| ${a.btn} | ${a.trigger} | ${a.guard} | ${a.result} | ${a.error || '-'} |`)
          .join('\n');
        const fRows = (sp.fields || [])
          .map((f) => `| \`${f.name}\` | ${f.label} | ${f.type} | ${f.required} | ${f.source || '-'} | ${f.display || '-'} | ${f.rule} |`)
          .join('\n');
        const tRows = (sp.transitions || [])
          .map((t) => `| ${t.from} | ${t.trigger} | ${t.role || '-'} | ${t.to} | ${t.effect || t.guard || '-'} |`)
          .join('\n');
        return `## ${sp.title} (\`${pid}\`)\n${sp.summary ? `\n> ${sp.summary}\n` : ''}\n### 1. 交互行为与多态兜底\n${
          aRows ? `| 按钮/入口 | 触发 | 前置校验 | 正常结果 | 异常兜底 |\n| :--- | :--- | :--- | :--- | :--- |\n${aRows}\n` : ''
        }${(sp.sevenStates || []).map((s) => `- **${s.state}**：${s.desc}`).join('\n') || '- 无'}\n\n### 2. 字段数据字典\n| 字段 | 中文名 | 类型 | 必填 | 来源 | 展示 | 校验 |\n| :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n${fRows}\n\n### 3. 业务规则与状态迁移\n${
          (sp.bizRules || []).map((b) => `- ${b}`).join('\n') || '- 无'
        }\n${tRows ? `\n| 源状态 | 触发 | 角色 | 目标状态 | 后置动作 |\n| :--- | :--- | :--- | :--- | :--- |\n${tRows}\n` : ''}\n### 4. 权限矩阵与验收准则\n${(sp.rbac || []).map((r) => `- ${r}`).join('\n')}\n${(sp.acList || []).map((a) => `- [ ] ${a}`).join('\n')}\n`;
      })
      .join('\n---\n\n');
    const blob = new Blob([`# ${projectTitle} — 完整页面级 PRD 规格说明书\n\n${mdSections}`], {
      type: 'text/markdown;charset=utf-8;',
    });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${projectTitle}-完整PRD.md`;
    a.click();
  };

  return (
    <aside
      id="prd-drawer"
      className="flex flex-col border-l border-slate-200 bg-white shrink-0 z-30"
      style={{ width: wide ? '640px' : '410px' }}
    >
      <div className="px-3.5 py-2.5 bg-slate-900 text-white flex items-center justify-between gap-2 shrink-0">
        <div className="min-w-0">
          <div className="font-semibold text-sm text-white truncate">页面级 PRD 规格说明书</div>
          <div className="text-[11px] text-slate-300 truncate">
            {activeUcId ? `联动用例：${activeUcId}` : '随当前页面自动切换 · 四维工程规格'}
          </div>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <button
            id="btn-prd-wide"
            type="button"
            onClick={() => setWide((w) => !w)}
            className="px-2 py-1 text-[11px] rounded bg-slate-800 border border-slate-700 text-slate-200 hover:bg-slate-700 whitespace-nowrap"
          >
            {wide ? '窄屏' : '宽屏'}
          </button>
          <button
            id="btn-export-prd-md"
            type="button"
            onClick={handleExportMd}
            className="px-2 py-1 text-[11px] rounded bg-blue-700 hover:bg-blue-600 text-white whitespace-nowrap"
          >
            导出 MD
          </button>
          <button
            id="btn-close-prd"
            type="button"
            onClick={onClose}
            className="p-1 rounded hover:bg-slate-800 text-slate-300"
          >
            ✕
          </button>
        </div>
      </div>

      <div id="prd-drawer-tabs" className="px-3 pt-2 border-b border-slate-200 flex items-center gap-1 bg-slate-50/70 text-[11px] shrink-0">
        {(
          [
            ['page', '1.页面规则'],
            ['fields', '2.字段字典'],
            ['biz', '3.规则与状态机'],
            ['rbac', '4.权限与验收'],
          ] as [PrdTabKey, string][]
        ).map(([k, label]) => (
          <button
            key={k}
            type="button"
            onClick={() => setTab(k)}
            className={`px-2.5 py-1.5 rounded-t border-b-2 transition ${
              tab === k
                ? 'border-blue-700 text-blue-800 font-semibold bg-white'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <div id="prd-drawer-body" className="flex-1 overflow-y-auto p-3.5 space-y-3 text-xs min-h-0">
        <div className="p-2.5 rounded-lg bg-blue-50/70 border border-blue-200">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-blue-900">当前页：{spec.title}</span>
            <span className="font-mono text-[11px] text-blue-700">{activePageId}</span>
          </div>
          {spec.summary && <div className="text-[11px] text-slate-600 mt-1">{spec.summary}</div>}
        </div>

        {tab === 'page' && (
          <div className="space-y-2.5">
            {!!spec.actions?.length && (
              <>
                <div className="font-semibold text-slate-800">1.1 交互按钮与触发行为表</div>
                <div className="overflow-x-auto border border-slate-200 rounded-lg">
                  <table className="w-full text-[11px] min-w-[360px]">
                    <thead className="bg-slate-50 text-slate-500">
                      <tr>
                        <th className="p-1.5 text-left">按钮/入口</th>
                        <th className="p-1.5 text-left">前置校验</th>
                        <th className="p-1.5 text-left">结果与异常兜底</th>
                      </tr>
                    </thead>
                    <tbody>
                      {spec.actions.map((a, idx) => (
                        <tr key={idx} className="border-t border-slate-100">
                          <td className="p-1.5 font-medium text-blue-800">
                            {a.btn}
                            <div className="text-[10px] text-slate-400">{a.trigger}</div>
                          </td>
                          <td className="p-1.5 text-slate-700">{a.guard}</td>
                          <td className="p-1.5 text-slate-700">
                            {a.result}
                            {a.error && <div className="text-[10px] text-rose-600">{a.error}</div>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            {!!spec.sevenStates?.length && (
              <>
                <div className="font-semibold text-slate-800 pt-1">1.2 页面多态兜底清单</div>
                {spec.sevenStates.map((s, idx) => (
                  <div key={idx} className="p-2 rounded bg-slate-50 border border-slate-200 text-[11px]">
                    <strong className="text-slate-800">{s.state}：</strong>
                    {s.desc}
                  </div>
                ))}
              </>
            )}
          </div>
        )}

        {tab === 'fields' && (
          <div>
            <div className="font-semibold text-slate-800 mb-1.5">
              2.1 字段级数据字典（{spec.fields?.length || 0} 项）
            </div>
            {spec.fields?.length ? (
              <div className="overflow-x-auto border border-slate-200 rounded-lg">
                <table className="w-full text-[11px] min-w-[460px]">
                  <thead className="bg-slate-50 text-slate-500">
                    <tr>
                      <th className="p-1.5 text-left">字段/中文名</th>
                      <th className="p-1.5 text-left">类型/必填</th>
                      <th className="p-1.5 text-left">数据来源</th>
                      <th className="p-1.5 text-left">展示与校验规则</th>
                    </tr>
                  </thead>
                  <tbody>
                    {spec.fields.map((f, idx) => (
                      <tr key={idx} className="border-t border-slate-100">
                        <td className="p-1.5 font-mono text-blue-800 whitespace-nowrap">
                          {f.name}
                          <div className="text-slate-600 font-sans">{f.label}</div>
                        </td>
                        <td className="p-1.5 whitespace-nowrap">
                          {f.type}
                          <div className="text-slate-500">{f.required}</div>
                        </td>
                        <td className="p-1.5 text-slate-600 whitespace-nowrap">{f.source || '-'}</td>
                        <td className="p-1.5 text-slate-700">
                          {f.display && <div className="text-[10px] text-blue-700">{f.display}</div>}
                          {f.rule}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="text-slate-400">暂无字段字典</div>
            )}
          </div>
        )}

        {tab === 'biz' && (
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-slate-800">3.1 业务规则与状态迁移</span>
              {onNavigate && (
                <button
                  type="button"
                  onClick={() => onNavigate('blueprint')}
                  className="text-[11px] text-blue-700 hover:underline"
                >
                  查看流程图 →
                </button>
              )}
            </div>
            {(spec.bizRules || []).map((x, idx) => (
              <div key={idx} className="p-2 rounded bg-slate-50 border border-slate-200 leading-relaxed">
                {x}
              </div>
            ))}
            {!!spec.transitions?.length && (
              <div className="overflow-x-auto border border-slate-200 rounded-lg">
                <table className="w-full text-[11px] min-w-[380px]">
                  <thead className="bg-slate-50 text-slate-500">
                    <tr>
                      <th className="p-1.5 text-left">状态迁移</th>
                      <th className="p-1.5 text-left">触发/岗位</th>
                      <th className="p-1.5 text-left">后置动作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {spec.transitions.map((t, idx) => (
                      <tr key={idx} className="border-t border-slate-100">
                        <td className="p-1.5 font-mono whitespace-nowrap">
                          {t.from} → <strong>{t.to}</strong>
                        </td>
                        <td className="p-1.5">
                          {t.trigger}
                          {t.role && <div className="text-[10px] text-slate-400">{t.role}</div>}
                        </td>
                        <td className="p-1.5 text-slate-700">{t.effect || t.guard || '-'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {!!spec.errorCodes?.length && (
              <>
                <div className="font-semibold text-slate-800 pt-1">3.2 异常错误码字典</div>
                {spec.errorCodes.map((e, idx) => (
                  <div key={idx} className="p-2 rounded bg-rose-50/60 border border-rose-200 text-[11px]">
                    <strong className="font-mono text-rose-800">{e.code}</strong>：{e.msg}
                    <div className="text-slate-600 mt-0.5">处理：{e.handle}</div>
                  </div>
                ))}
              </>
            )}
          </div>
        )}

        {tab === 'rbac' && (
          <div className="space-y-2.5">
            {roles.length > 0 && (
              <>
                <div className="font-semibold text-slate-800">4.1 四维权限控制矩阵</div>
                <div className="overflow-x-auto border border-slate-200 rounded-lg">
                  <table className="w-full text-[11px] min-w-[360px]">
                    <thead className="bg-slate-50 text-slate-500">
                      <tr>
                        <th className="p-1.5 text-left">岗位角色</th>
                        <th className="p-1.5 text-left">菜单准入</th>
                        <th className="p-1.5 text-left">数据范围</th>
                        <th className="p-1.5 text-left">成本脱敏</th>
                      </tr>
                    </thead>
                    <tbody>
                      {roles.map((r) => {
                        const visible = !r.allowedPages || r.allowedPages.includes('ALL') || r.allowedPages.includes(activePageId);
                        const isCur = r.id === currentRoleId;
                        return (
                          <tr key={r.id} className={`border-t border-slate-100 ${isCur ? 'bg-blue-50/70 font-medium' : ''}`}>
                            <td className="p-1.5 whitespace-nowrap">
                              {r.label}
                              {isCur && <span className="ml-1 text-[10px] text-blue-700">(当前)</span>}
                            </td>
                            <td className="p-1.5 whitespace-nowrap">
                              {visible ? <span className="text-emerald-700 font-semibold">✓ 可见</span> : <span className="text-slate-400">✗ 裁剪</span>}
                            </td>
                            <td className="p-1.5 font-mono text-[10px]">{r.scopeAccess || 'ALL'}</td>
                            <td className="p-1.5 whitespace-nowrap">{r.maskCost ? '*** 脱敏' : '明文可见'}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            {(spec.rbac || []).map((x, idx) => (
              <div key={idx} className="p-2 rounded bg-slate-50 border border-slate-200 leading-relaxed">
                {x}
              </div>
            ))}
            <div className="flex items-center justify-between pt-1">
              <span className="font-semibold text-slate-800">4.2 验收准则（AC Checklist）</span>
              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800">
                {passedCount}/{acItems.length} 已勾检
              </span>
            </div>
            {acItems.map((ac, idx) => {
              const key = `${activePageId}:${idx}`;
              return (
                <label
                  key={key}
                  className="flex items-start gap-2 p-2 rounded bg-emerald-50/40 border border-emerald-200 text-[11px] cursor-pointer"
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
