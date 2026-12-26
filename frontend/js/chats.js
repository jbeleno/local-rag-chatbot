import { deleteChat, listChats } from './api.js';
import { confirmDelete } from './confirm.js';
import { byId, el, iconButton } from './dom.js';
import { errorText } from './errors.js';
import { formatDate, onLanguage, t } from './i18n.js';
import { toast } from './notify.js';

/** The saved conversations. */
export class ChatList {
  constructor({ onOpen, onDeleted }) {
    this.list = byId('chatList');
    this.chats = [];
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
    } catch {
      return; // The banner already says that the server is not there
    }
    this.render();
  }

  render() {
    if (!this.chats.length) {
      this.list.replaceChildren(el('li', { class: 'side-empty' }, t('noChats')));
      return;
    }
    this.list.replaceChildren(...this.chats.map((chat) => this.row(chat)));
  }

  row(chat) {
    const name = chat.title || t('untitledChat');
    const detail = `${formatDate(chat.updated_at)} · ${t('messageCount', { n: chat.message_count })}`;
    const current = chat.session_id === this.currentId;
    return el(
      'li',
      { class: 'row', 'aria-current': current ? 'true' : null },
      el(
        'button',
        { type: 'button', class: 'row-main', onclick: () => this.handlers.onOpen(chat.session_id) },
        el('span', { class: 'row-title' }, name),
        el('span', { class: 'row-detail' }, detail),
      ),
      iconButton('trash', t('deleteChat', { name }), () => this.remove(chat)),
    );
  }

  async remove(chat) {
    const accepted = await confirmDelete({
      title: t('deleteChatTitle'),
      text: t('deleteChatText', { n: chat.message_count }),
      action: t('delete'),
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
