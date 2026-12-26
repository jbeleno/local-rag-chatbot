import { acceptProvider, getProvider } from './api.js';
import { confirm } from './confirm.js';
import { t } from './i18n.js';

const RECENT = 3;
const LOCAL_PAGE = ['localhost', '127.0.0.1', '[::1]'];
const DEFAULT = { provider: 'ollama', model: '' };

const saved = read();
// What the server says about the choice: its name, who receives the questions and if that was accepted
let info = null;

function read() {
  const empty = { choice: DEFAULT, recent: {} };
  try {
    return { ...empty, ...JSON.parse(localStorage.getItem('models')) };
  } catch {
    return empty;
  }
}

/** Who will answer the next question. An empty model is the usual one of the provider. */
export const getChoice = () => ({
  provider: saved.choice.provider,
  model: info?.model || saved.choice.model,
});
export const getChoiceInfo = () => info;
export const recentModels = (provider) => saved.recent[provider] ?? [];
export const providerName = ({ name, address }) =>
  name || address.replace(/^https?:\/\//, '') || t('customProvider');

/** Call `render` every time the choice changes. */
export const onChoice = (render) => document.addEventListener('modelchange', render);

/** Ask the server again: the address, the key or the consent may have changed. */
export async function refreshChoice() {
  const asked = saved.choice;
  let answer = null;
  try {
    answer = await getProvider(asked.provider, asked.model);
  } catch (error) {
    if (error.code === 'provider_unknown') saved.choice = DEFAULT;
  }
  // Another model was chosen while the answer was on its way
  if (asked !== saved.choice && answer) return;
  info = answer;
  document.dispatchEvent(new Event('modelchange'));
}

export function choose(provider, model) {
  saved.choice = { provider, model };
  info = null;
  saved.recent[provider] = [...new Set([model, ...recentModels(provider)])].slice(0, RECENT);
  localStorage.setItem('models', JSON.stringify(saved));
  return refreshChoice();
}

/** Page, server and model on this computer: only then nothing leaves it. */
export const staysHere = () => info?.sends_to === null && LOCAL_PAGE.includes(location.hostname);

/** The name and the address of who receives the questions, or nothing if they stay in the server. */
export function receiver() {
  if (!info?.sends_to) return '';
  return info.name ? `${info.name} (${info.sends_to})` : info.sends_to;
}

/** The first time that a receiver is used, the user has to accept it. False if they do not. */
export async function ensureAccepted() {
  if (!info) await refreshChoice();
  if (!info?.sends_to || info.is_accepted) return true;
  const who = receiver();
  const accepted = await confirm({
    title: t('consentTitle', { who }),
    text: [t('consentText'), info.is_gateway && t('consentGateway'), t('consentStays')].filter(Boolean),
    action: t('consentAction'),
  });
  if (!accepted) return false;
  info = await acceptProvider(info.id, info.model, info.sends_to);
  return true;
}
