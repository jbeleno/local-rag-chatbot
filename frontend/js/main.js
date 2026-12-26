import { ChatList } from './chats.js';
import { Composer } from './composer.js';
import { Conversation } from './conversation.js';
import { DocumentList } from './documents.js';
import { byId } from './dom.js';
import { errorText } from './errors.js';
import { watchHealth } from './health.js';
import { getLanguage, setLanguage, t, translatePage } from './i18n.js';
import { toast } from './notify.js';
import { Reader } from './reader.js';
import { setupTheme } from './theme.js';
import { renderWelcome } from './welcome.js';

const app = byId('app');
const narrow = matchMedia('(max-width: 800px)');

const reader = new Reader();
const documents = new DocumentList({
  onOpen: (document) => {
    closeSide();
    reader.open({ document_id: document.id, filename: document.filename }, window.document.activeElement);
  },
  onChange: () => conversation.isEmpty && conversation.refresh(),
  onDeleted: (documentId) => reader.closeIfShowing(documentId),
});
const composer = new Composer({
  onAsk: (question, mode) => conversation.ask(question, mode),
  onStop: () => conversation.stop(),
});
const conversation = new Conversation({
  renderWelcome: () => renderWelcome(documents, () => documents.pick()),
  onOpenSource: (citation, trigger) => {
    const latest = documents.documents.find((d) => d.id === citation.document_id)?.version;
    reader.open({ ...citation, latest }, trigger);
  },
  onBusy: (busy) => composer.setBusy(busy),
  onSaved: () => refreshChats(),
  onUnanswered: (question) => composer.restore(question),
});
const chats = new ChatList({
  onOpen: (sessionId) => openChat(sessionId),
  onDeleted: (sessionId) => sessionId === conversation.sessionId && startChat(),
});

async function refreshChats() {
  await chats.refresh(conversation.sessionId);
  const title = chats.title(conversation.sessionId);
  byId('chatTitle').textContent = title || t('newChat');
  document.title = title ? `${title} · ${t('appName')}` : t('appName');
}

function startChat() {
  conversation.startNew();
  reader.close();
  closeSide();
  refreshChats();
  composer.focus();
}

async function openChat(sessionId) {
  closeSide();
  reader.close();
  try {
    await conversation.open(sessionId);
  } catch (error) {
    toast(errorText(error.code));
  }
  await refreshChats();
}

function openSide() {
  app.dataset.side = 'open';
  byId('sideOpen').setAttribute('aria-expanded', 'true');
  byId('main').inert = true;
  byId('sideClose').focus();
}

function closeSide() {
  if (!app.dataset.side) return;
  delete app.dataset.side;
  byId('sideOpen').setAttribute('aria-expanded', 'false');
  byId('main').inert = false;
  byId('sideOpen').focus();
}

function handleKeys(event) {
  const writing = event.target.closest?.('input, textarea, select, dialog');
  if (event.key === '/' && !writing) {
    event.preventDefault();
    composer.focus();
  }
  if (event.key !== 'Escape' || byId('confirmDialog').open) return;
  if (app.dataset.side) closeSide();
  else if (reader.isOpen) reader.close();
  else conversation.stop();
}

translatePage();
setupTheme();
byId('languageSelect').value = getLanguage();
byId('languageSelect').addEventListener('change', (event) => {
  setLanguage(event.target.value);
  refreshChats();
});
byId('sideOpen').addEventListener('click', openSide);
byId('sideClose').addEventListener('click', closeSide);
byId('scrim').addEventListener('click', closeSide);
narrow.addEventListener('change', closeSide);
document.addEventListener('keydown', handleKeys);
for (const button of document.querySelectorAll('[data-new-chat]')) {
  button.addEventListener('click', startChat);
}

const loadLists = () => Promise.all([documents.refresh(), refreshChats()]);
loadLists();
watchHealth({
  onChange: () => {
    composer.render();
    if (conversation.isEmpty) conversation.refresh();
  },
  onReconnect: loadLists,
});
composer.focus();
