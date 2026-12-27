// Playwright locator.evaluate: measure before scrolling horizontally.
el => {
  const rect = el.getBoundingClientRect();
  let clip_left = 0, clip_right = window.innerWidth;
  for (let p = el.parentElement; p; p = p.parentElement) {
    if (getComputedStyle(p).overflowX === 'visible') continue;
    const x = p.getBoundingClientRect().left + p.clientLeft;
    clip_left = Math.max(clip_left, x);
    clip_right = Math.min(clip_right, x + p.clientWidth);
  }
  const y = rect.top + rect.height / 2;
  return {page: el.closest('[data-page-id]')?.getAttribute('data-page-id'),
    action: el.id || el.getAttribute('data-action-id'), state: el.getAttribute('data-layout-state') || 'default',
    width: window.innerWidth, left: rect.left, right: rect.right, clip_left, clip_right,
    unobstructed: rect.top >= 0 && rect.bottom <= window.innerHeight && rect.height > 0 && [0.25, 0.5, 0.75].every(f =>
      el.contains(document.elementFromPoint(rect.left + rect.width * f, y)))};
}
