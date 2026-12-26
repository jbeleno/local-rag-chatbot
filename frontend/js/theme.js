import { byId } from './dom.js';
import { onLanguage, t } from './i18n.js';

const NEXT = { auto: 'light', light: 'dark', dark: 'auto' };
const LABEL = { auto: 'themeAuto', light: 'themeLight', dark: 'themeDark' };

export function setupTheme() {
  const button = byId('themeButton');
  const root = document.documentElement;
  const current = () => root.dataset.theme ?? 'auto';

  button.addEventListener('click', () => {
    const next = NEXT[current()];
    if (next === 'auto') {
      delete root.dataset.theme;
      localStorage.removeItem('theme');
    } else {
      root.dataset.theme = next;
      localStorage.setItem('theme', next);
    }
    label();
  });

  const label = () => {
    button.title = t(LABEL[current()]);
    button.setAttribute('aria-label', button.title);
  };
  onLanguage(label);
}
