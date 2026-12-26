import en from './locales/en.js';
import es from './locales/es.js';

const LOCALES = { es, en };
let language = initialLanguage();

function initialLanguage() {
  const saved = localStorage.getItem('language');
  if (saved in LOCALES) return saved;
  return navigator.language.startsWith('en') ? 'en' : 'es';
}

export const getLanguage = () => language;

export function t(key, values = {}) {
  const text = LOCALES[language][key] ?? key;
  return text.replace(/\{(\w+)\}/g, (_, name) => values[name] ?? '');
}

export const hasText = (key) => key in LOCALES[language];

export function setLanguage(next) {
  language = next;
  localStorage.setItem('language', next);
  translatePage();
  document.dispatchEvent(new Event('languagechange'));
}

/** Call `render` now and every time the language changes. */
export function onLanguage(render) {
  document.addEventListener('languagechange', render);
  render();
}

export function translatePage() {
  document.documentElement.lang = language;
  for (const node of document.querySelectorAll('[data-i18n]')) node.textContent = t(node.dataset.i18n);
  for (const node of document.querySelectorAll('[data-i18n-label]')) {
    const label = t(node.dataset.i18nLabel);
    node.setAttribute('aria-label', label);
    if (node.tagName === 'BUTTON') node.title = label;
  }
}

export function formatDate(iso) {
  const date = new Date(iso);
  const today = date.toDateString() === new Date().toDateString();
  const format = today
    ? { hour: '2-digit', minute: '2-digit' }
    : { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' };
  return new Intl.DateTimeFormat(language, format).format(date);
}

export const formatNumber = (number) =>
  new Intl.NumberFormat(language, { maximumFractionDigits: 6 }).format(number);
