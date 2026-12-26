import { el } from './dom.js';
import { getHealthInfo } from './health.js';
import { t } from './i18n.js';
import { receiver, staysHere } from './model-choice.js';

/** What an empty chat shows: how to start, or what can be asked. */
export function renderWelcome({ isLoaded, documents }, onPick) {
  if (!isLoaded) return '';
  const documentCount = documents.length;
  if (documentCount) {
    const key = documentCount === 1 ? 'welcomeTextOne' : 'welcomeText';
    return el(
      'div',
      { class: 'welcome' },
      el('h2', {}, t('welcomeTitle')),
      el('p', {}, t(key, { n: documentCount })),
    );
  }
  return el(
    'div',
    { class: 'welcome' },
    el('h2', {}, t('welcomeEmptyTitle')),
    el('p', {}, t('welcomeEmptyText'), ' ', privacy()),
    el(
      'div',
      { class: 'drop' },
      el('button', { type: 'button', class: 'button button-primary', 'data-key': 'pick', onclick: onPick }, t('chooseFiles')),
      el('p', {}, t('dropText', { mb: getHealthInfo().max_upload_mb })),
    ),
  );
}

function privacy() {
  if (staysHere()) return t('welcomeStays');
  return receiver() ? t('welcomeLeaves') : '';
}
