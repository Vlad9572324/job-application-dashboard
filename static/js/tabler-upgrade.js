/* Progressive Tabler migration for static and snapshot-rendered dashboard controls. */
(() => {
  const themeKey = 'hh-dashboard-theme';

  function setTheme(theme) {
    document.documentElement.dataset.bsTheme = theme;
    localStorage.setItem(themeKey, theme);
    const button = document.getElementById('theme-btn');
    if (button) {
      const dark = theme === 'dark';
      button.textContent = dark ? '☀️ Светлая' : '🌙 Тёмная';
      button.title = dark ? 'Включить светлую тему' : 'Включить тёмную тему';
      button.setAttribute('aria-pressed', String(dark));
    }
  }

  function initTheme() {
    const saved = localStorage.getItem(themeKey);
    const preferred = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    setTheme(saved === 'dark' || saved === 'light' ? saved : preferred);
    document.getElementById('theme-btn')?.addEventListener('click', () => {
      setTheme(document.documentElement.dataset.bsTheme === 'dark' ? 'light' : 'dark');
    });
  }

  function each(root, selector, callback) {
    if (root.matches?.(selector)) callback(root);
    root.querySelectorAll(selector).forEach(callback);
  }

  function upgradeButton(el) {
    if (el.matches('.nav-link')) return;
    const classes = new Set(el.classList);
    classes.add('btn');
    classes.add('btn-sm');
    if (![...classes].some(c => /^btn-(?:(?:outline|ghost)-)?(?:primary|secondary|success|warning|danger|info)$/.test(c))) {
      classes.add(el.matches('.confirm-ok, .apply-btn') ? 'btn-primary' : 'btn-outline-secondary');
    }
    const className = [...classes].join(' ');
    if (el.className !== className) el.className = className;
    if (el.tagName === 'BUTTON' && !el.hasAttribute('type')) el.type = 'button';
    // Old snapshot handlers still set presentation inline. Preserve layout and
    // profile-specific --tblr-btn-* variables, while Tabler owns button states.
    for (const prop of [...el.style]) {
      if (/^(?:color|background(?:-.*)?|border(?:-.*)?|font(?:-.*)?|padding(?:-.*)?|line-height|letter-spacing|text-transform|text-shadow|box-shadow|cursor|transition)$/.test(prop)) {
        el.style.removeProperty(prop);
      }
    }
  }

  function upgrade(root = document) {
    each(root, 'input.apply-input:not([type="checkbox"]), textarea.apply-input', el => {
      el.classList.add('form-control');
    });
    each(root, 'select.apply-input', el => el.classList.add('form-select'));
    each(root, 'button, a.btn-sm, a.feat3-editor-btn, label.btn-sm', upgradeButton);
    root.querySelectorAll('.applied-table, .db-table').forEach(el => {
      el.classList.add('table', 'table-vcenter', 'table-hover');
    });
    root.querySelectorAll('.acc-actions, .applied-filters, .db-filters, #log-filters').forEach(el => {
      el.classList.add('tabler-control-row');
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    upgrade();
    new MutationObserver(records => {
      for (const record of records) {
        if (record.type === 'attributes') {
          if (record.target.matches('button, a.btn-sm, a.feat3-editor-btn, label.btn-sm')) upgradeButton(record.target);
          continue;
        }
        record.addedNodes.forEach(node => {
          if (node.nodeType === Node.ELEMENT_NODE) upgrade(node);
        });
      }
    }).observe(document.body, {childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'style']});
  });
})();
