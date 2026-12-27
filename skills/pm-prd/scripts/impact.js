// Read only measured fields supplied by the application after a successful write.
// Both JS and TypeScript bundles use this same source.
if (typeof window !== 'undefined') {
  window.addEventListener('pm-os:impact', event => {
    if (!(event instanceof CustomEvent)) return;
    document.getElementById('pm-os-impact')?.remove();
    const { uc, before, after } = event.detail || {};
    const contract = Object.entries(PM_OS_IMPACT_FIELDS).find(([id]) => id === uc)?.[1];
    if (!contract || !before || !after) return;
    const panel = document.createElement('dialog');
    panel.id = 'pm-os-impact';
    panel.setAttribute('aria-label', '本次操作影响');
    panel.style.cssText = 'margin:auto;border:1px solid #d8dfe9;border-radius:12px;padding:20px;background:white;color:#172b45;max-width:95vw;overflow:auto;font:14px/1.6 system-ui';
    const title = document.createElement('strong');
    title.textContent = '本次操作影响';
    panel.append(title);
    const table = document.createElement('table');
    table.style.cssText = 'margin:12px 0;border-collapse:collapse;font-variant-numeric:tabular-nums';
    const rows = [['字段','操作前','操作后','变化']];
    for (const [field,label] of Object.entries(contract)) {
      const a = before[field], b = after[field];
      if (!Number.isSafeInteger(a) || !Number.isSafeInteger(b) || !Number.isSafeInteger(b-a)) continue;
      rows.push([String(label),String(a),String(b),(b>a?'+':'')+String(b-a)]);
    }
    if (rows.length === 1) return;
    for (const [i,values] of rows.entries()) {
      const tr = table.insertRow();
      for (const value of values) {
        const cell = document.createElement(i ? 'td' : 'th');
        cell.textContent = value;
        cell.style.cssText = 'padding:8px;text-align:start;border-bottom:1px solid #e5e9f0;white-space:nowrap';
        tr.append(cell);
      }
    }
    const close = document.createElement('button');
    close.textContent = '关闭';
    close.style.cssText = 'float:right;border:0;background:#1557b0;color:white;padding:6px 16px;border-radius:6px;cursor:pointer';
    close.onclick = () => panel.close();
    panel.onclose = () => panel.remove();
    panel.append(table,close);
    document.body.append(panel);
    panel.showModal();
  });
  const clearImpact = () => document.getElementById('pm-os-impact')?.remove();
  window.addEventListener('pm-os:scope-change', clearImpact);
  window.addEventListener('change', event => {
    if (event.target instanceof Element && event.target.matches('#hdr-role-select,#hdr-scope-select,[data-pm-scope]')) clearImpact();
  }, true);
}
