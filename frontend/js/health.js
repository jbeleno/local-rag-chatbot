import { getHealth } from './api.js';
import { byId, el } from './dom.js';
import { onLanguage, t } from './i18n.js';

const CHECK_MS = 15000;
const RETRY_MS = 3000;
// Ollama sends the questions for these models to its own servers
const CLOUD_MODEL = /[-:]cloud$/;
const LOCAL = ['localhost', '127.0.0.1', '[::1]'];

let info = { max_upload_mb: 50, llm_model: '', llm_status: 'ready', ollama_url: '' };
let online = true;

export const getHealthInfo = () => info;

/** Everything runs on this computer: the page, the server and the model. */
export function isLocal() {
  if (!info.ollama_url || CLOUD_MODEL.test(info.llm_model)) return false;
  const hosts = [location.hostname, new URL(info.ollama_url).hostname];
  return hosts.every((host) => LOCAL.includes(host));
}

/** Watch the server and Ollama, and explain in the banner how to fix what is missing. */
export function watchHealth({ onChange, onReconnect }) {
  let timer = 0;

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
    timer = setTimeout(check, online && info.llm_status === 'ready' ? CHECK_MS : RETRY_MS);
  }

  document.addEventListener('visibilitychange', check);
  onLanguage(render);
  return check();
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
  if (info.llm_status === 'unreachable') {
    return [t('bannerUnreachable'), el('code', {}, 'ollama serve')];
  }
  if (info.llm_status === 'model_missing') {
    return [t('bannerMissing'), el('code', {}, `ollama pull ${info.llm_model}`)];
  }
  return [];
}
