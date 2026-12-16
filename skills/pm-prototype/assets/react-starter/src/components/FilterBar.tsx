import React from 'react';

export interface FilterSelectOption {
  label: string;
  value: string;
}

export interface FilterSelectField {
  key: string;
  label: string;
  value: string;
  options: FilterSelectOption[];
  onChange: (val: string) => void;
}

export interface FilterBarProps {
  keyword?: string;
  keywordPlaceholder?: string;
  onKeywordChange?: (val: string) => void;
  selects?: FilterSelectField[];
  dateStart?: string;
  dateEnd?: string;
  onDateStartChange?: (val: string) => void;
  onDateEndChange?: (val: string) => void;
  extra?: React.ReactNode;
  onSearch: () => void;
  onReset: () => void;
  totalCount?: number;
}

/**
 * 企业级标准列表页筛选栏（对标国内主流中后台视觉与交互规范）：
 * 关键词搜索 + 多维业务筛选 + 可选日期范围 + 显式「查询」主按钮与「重置」次按钮。
 */
export const FilterBar: React.FC<FilterBarProps> = ({
  keyword,
  keywordPlaceholder = '输入名称、编号或手机号搜索',
  onKeywordChange,
  selects = [],
  dateStart,
  dateEnd,
  onDateStartChange,
  onDateEndChange,
  extra,
  onSearch,
  onReset,
  totalCount,
}) => {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSearch();
      }}
      className="bg-white border border-slate-200/90 rounded-xl p-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] flex flex-wrap items-center gap-2.5"
    >
      {onKeywordChange && (
        <input
          type="text"
          value={keyword || ''}
          onChange={(e) => onKeywordChange(e.target.value)}
          placeholder={keywordPlaceholder}
          className="h-9 px-3 rounded-lg border border-slate-200 bg-slate-50/40 text-xs text-slate-800 placeholder:text-slate-400 focus:bg-white focus:border-blue-500 focus:outline-none w-56"
        />
      )}

      {selects.map((sel) => (
        <select
          key={sel.key}
          aria-label={sel.label}
          value={sel.value}
          onChange={(e) => sel.onChange(e.target.value)}
          className="h-9 px-2.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-700 focus:border-blue-500 focus:outline-none min-w-[120px]"
        >
          {sel.options.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      ))}

      {onDateStartChange && onDateEndChange && (
        <div className="flex items-center gap-1.5 text-xs text-slate-500">
          <input
            type="date"
            aria-label="开始日期"
            value={dateStart || ''}
            onChange={(e) => onDateStartChange(e.target.value)}
            className="h-9 px-2.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-700 focus:border-blue-500 focus:outline-none"
          />
          <span>至</span>
          <input
            type="date"
            aria-label="结束日期"
            value={dateEnd || ''}
            onChange={(e) => onDateEndChange(e.target.value)}
            className="h-9 px-2.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-700 focus:border-blue-500 focus:outline-none"
          />
        </div>
      )}

      {extra}

      <div className="flex items-center gap-2 ml-auto">
        {typeof totalCount === 'number' && (
          <span className="text-xs text-slate-500 mr-1 whitespace-nowrap">共 {totalCount} 条</span>
        )}
        <button
          type="submit"
          className="h-9 px-4 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium transition whitespace-nowrap shadow-sm"
        >
          查询
        </button>
        <button
          type="button"
          onClick={onReset}
          className="h-9 px-3.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-medium transition whitespace-nowrap"
        >
          重置
        </button>
      </div>
    </form>
  );
};
