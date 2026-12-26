import { getHealth } from './api.js';
import { byId, el } from './dom.js';
import { onLanguage, t } from './i18n.js';
import { getChoice, onChoice } from './model-choice.js';

const CHECK_MS = 15000;
const RETRY_MS = 3000;

let info = { max_upload_mb: 50, llm_model: '', llm_status: 'ready' };
let online = true;
let onOther = () => {};

export const getHealthInfo = () => info;

/** Watch the server and Ollama, and explain in the banner how to fix what is missing. */
export function watchHealth({ onChange, onReconnect, onOtherModel }) {
  let timer = 0;
  onOther = onOtherModel;

  async function check() {
    clearTimeout(timer);
    if (document.hidden) return;
    const wasOnline = online;
    try {
      info = await getHealth();
      online = true;
    } catch {
      online = false;
    }
    render();
    onChange();
    if (online && !wasOnline) onReconnect();
    timer = setTimeout(check, online && !isModelMissing() ? CHECK_MS : RETRY_MS);
  }

  document.addEventListener('visibilitychange', check);
  onChoice(render);
  onLanguage(render);
  return check();
}

/** The model of the settings is not ready, and it is the one that has to answer. */
function isModelMissing() {
  const { provider, model } = getChoice();
  if (provider !== 'ollama' || info.llm_status === 'ready') return false;
  return info.llm_status === 'unreachable' || !model || model === info.llm_model;
}

function render() {
  const banner = byId('banner');
  const content = bannerContent();
  const text = content.map((part) => part.textContent ?? part).join(' ');
  // Rewriting the same text would make screen readers repeat it on every check
  if (banner.dataset.text === text) return;
  banner.dataset.text = text;
  banner.hidden = !content.length;
  banner.replaceChildren(...content);
}

function bannerContent() {
  if (!online) return [t('bannerOffline')];
  if (!isModelMissing()) return [];
  const other = el('button', { type: 'button', class: 'link', onclick: () => onOther() }, t('useOtherModel'));
  const [reason, command] =
    info.llm_status === 'unreachable'
      ? ['bannerUnreachable', 'ollama serve']
      : ['bannerMissing', `ollama pull ${info.llm_model}`];
  return [t(reason), el('code', {}, command), other];
}
