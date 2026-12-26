import { ask, getMessages } from './api.js';
import { AnswerView } from './answer-view.js';
import { byId, el, replaceKeepingFocus } from './dom.js';
import { onLanguage, t } from './i18n.js';
import { getChoice, getChoiceInfo, refreshChoice } from './model-choice.js';
import { announce } from './notify.js';

const NEAR_BOTTOM = 80;
// After a stop, the server needs a moment to save what was written
const SAVE_MS = 400;

// Not randomUUID: it only exists over https or on localhost
const newSessionId = () => {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return `session_${Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')}`;
};

/** The current chat: its messages, the answer in progress and how to stop it. */
export class Conversation {
  constructor({ renderWelcome, canAsk, onOpenSource, onSettings, onBusy, onSaved, onUnanswered }) {
    this.thread = byId('thread');
    this.column = byId('messages');
    this.renderWelcome = renderWelcome;
    this.handlers = { canAsk, onOpenSource, onSettings, onBusy, onSaved, onUnanswered };
    this.sessionId = newSessionId();
    this.views = [];
    this.stopping = null;
    onLanguage(() => this.refresh());
  }

  get isEmpty() {
    return !this.views.length;
  }

  /** Redraw after a change of language, or of documents while the chat is empty. */
  refresh() {
    if (this.isEmpty) replaceKeepingFocus(this.column, this.renderWelcome());
    for (const view of this.views) view.render();
  }

  startNew() {
    this.stop();
    this.opening = null;
    this.sessionId = newSessionId();
    this.clear();
    this.refresh();
  }

  async open(sessionId) {
    this.stop();
    this.opening = sessionId;
    const messages = await getMessages(sessionId);
    if (this.opening !== sessionId) return;
    this.sessionId = sessionId;
    this.clear();
    for (const message of messages) {
      if (message.role === 'user') this.addQuestion(message.content);
      else this.addAnswer(savedAnswer(message), this.lastQuestion);
    }
    this.refresh();
    this.scrollToEnd();
  }

  clear() {
    this.views = [];
    this.column.replaceChildren();
  }

  stop() {
    this.stopping?.abort();
  }

  async ask(question, mode) {
    if (this.isEmpty) this.clear();
    const bubble = this.addQuestion(question);
    const choice = getChoice();
    const asked = { name: getChoiceInfo()?.name, model: choice.model };
    const start = { phase: 'searching', createdAt: new Date().toISOString(), asked };
    const view = this.addAnswer(start, question, mode);
    this.scrollToEnd();
    const stopping = new AbortController();
    this.stopping = stopping;
    this.handlers.onBusy(true);
    announce(t('searching'));
    const sessionId = this.sessionId;
    try {
      await this.receive(view, ask(question, { sessionId, mode, choice, signal: stopping.signal }));
      announce(t('answerReady'));
    } catch (error) {
      if (stopping.signal.aborted) this.endStopped(view, bubble, question);
      else view.update({ phase: 'error', error: error.code ?? 'internal' });
    } finally {
      if (this.stopping === stopping) {
        this.stopping = null;
        this.handlers.onBusy(false);
      }
      setTimeout(this.handlers.onSaved, stopping.signal.aborted ? SAVE_MS : 0);
    }
  }

  async receive(view, events) {
    for await (const { event, data } of events) {
      const follow = this.isNearEnd();
      if (event === 'sources') {
        const reading = data.relevant_chunks.map((chunk) => chunk.metadata.filename);
        view.update({ phase: reading.length ? 'reading' : 'searching', reading, answeredBy: data.answered_by });
      } else if (event === 'token') {
        view.update({ phase: 'writing', text: view.answer.text + data.text });
      } else {
        view.update(finishedAnswer(data));
      }
      if (follow) requestAnimationFrame(() => this.scrollToEnd());
    }
  }

  /** Stopped with nothing written: nothing was saved, so the question goes back to the box. */
  endStopped(view, bubble, question) {
    if (view.answer.text) {
      view.update({ phase: 'stopped' });
      return;
    }
    this.views = this.views.filter((other) => other !== view);
    view.element.remove();
    bubble.remove();
    this.refresh();
    if (view.belongsTo === this.sessionId) this.handlers.onUnanswered(question);
  }

  addQuestion(question) {
    this.lastQuestion = question;
    const bubble = el('div', { class: 'question' }, question);
    this.column.append(bubble);
    return bubble;
  }

  addAnswer(answer, question, mode = 'docs') {
    const view = new AnswerView(answer, {
      onOpenSource: this.handlers.onOpenSource,
      onSettings: this.handlers.onSettings,
      onRetry: async () => {
        // What failed may be fixed now, or the permission withdrawn in another window
        await refreshChoice();
        if (!(await this.handlers.canAsk())) return;
        view.element.previousElementSibling?.remove();
        view.element.remove();
        this.views = this.views.filter((other) => other !== view);
        this.ask(question, mode);
      },
    });
    view.belongsTo = this.sessionId;
    this.views.push(view);
    this.column.append(view.element);
    return view;
  }

  isNearEnd() {
    const { scrollHeight, scrollTop, clientHeight } = this.thread;
    return scrollHeight - scrollTop - clientHeight < NEAR_BOTTOM;
  }

  scrollToEnd() {
    this.thread.scrollTop = this.thread.scrollHeight;
  }
}

function finishedAnswer(data) {
  const hasSources = data.citations.length || data.web_results.length;
  return {
    phase: 'done',
    text: data.answer,
    citations: data.citations,
    web: data.web_results,
    unsupported: data.unsupported,
    found: data.found,
    answeredBy: data.answered_by,
    usage: data.usage,
    closest: hasSources ? [] : data.relevant_chunks.slice(0, 3).map(closestPassage),
  };
}

const closestPassage = ({ content, metadata }) => ({ ...metadata, quote: content });

function savedAnswer(message) {
  return {
    phase: message.status === 'stopped' ? 'stopped' : 'done',
    text: message.content,
    citations: message.citations,
    web: message.metadata?.web_results?.filter((result) => result.number) ?? [],
    unsupported: message.metadata?.unsupported ?? [],
    answeredBy: message.metadata?.answered_by,
    usage: message.metadata?.usage,
    createdAt: message.created_at,
  };
}
