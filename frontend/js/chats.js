import { deleteChat, listChats } from './api.js';
import { confirm } from './confirm.js';
import { byId, el, iconButton, replaceKeepingFocus } from './dom.js';
import { errorText } from './errors.js';
import { formatDate, onLanguage, t } from './i18n.js';
import { toast } from './notify.js';

/** The saved conversations. */
export class ChatList {
  constructor({ onOpen, onDeleted }) {
    this.list = byId('chatList');
    this.chats = [];
    this.isLoaded = false;
    this.currentId = null;
    this.handlers = { onOpen, onDeleted };
    onLanguage(() => this.render());
  }

  title(sessionId) {
    const chat = this.chats.find((c) => c.session_id === sessionId);
    return chat ? chat.title || t('untitledChat') : '';
  }

  async refresh(currentId = this.currentId) {
    this.currentId = currentId;
    try {
      this.chats = await listChats();
      this.isLoaded = true;
    } catch {
      return; // The banner already says that the server is not there
    }
    this.render();
  }

  render() {
    const empty = el('li', { class: 'side-empty' }, t(this.isLoaded ? 'noChats' : 'loading'));
    const rows = this.chats.map((chat) => this.row(chat));
    replaceKeepingFocus(this.list, ...(rows.length ? rows : [empty]));
  }

  row(chat) {
    const id = chat.session_id;
    const name = chat.title || t('untitledChat');
    const detail = `${formatDate(chat.updated_at)} · ${t('messageCount', { n: chat.message_count })}`;
    const current = id === this.currentId;
    return el(
      'li',
      { class: 'row', 'aria-current': current ? 'true' : null },
      el(
        'button',
        {
          type: 'button',
          class: 'row-main',
          'data-key': `open-${id}`,
          onclick: () => this.handlers.onOpen(id),
        },
        el('span', { class: 'row-title' }, name),
        el('span', { class: 'row-detail' }, detail),
      ),
      iconButton('trash', t('deleteChat', { name }), () => this.remove(chat), {
        'data-key': `delete-${id}`,
      }),
    );
  }

  async remove(chat) {
    const accepted = await confirm({
      title: t('deleteChatTitle'),
      text: t('deleteChatText', { n: chat.message_count }),
      action: t('delete'),
      isDangerous: true,
    });
    if (!accepted) return;
    try {
      await deleteChat(chat.session_id);
      this.handlers.onDeleted(chat.session_id);
    } catch (error) {
      toast(errorText(error.code));
    }
    await this.refresh();
  }
}
