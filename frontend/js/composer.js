import { byId, icon } from './dom.js';
import { isLocal } from './health.js';
import { onLanguage, t } from './i18n.js';

/** The box where the question is written. */
export class Composer {
  constructor({ onAsk, onStop }) {
    this.form = byId('composer');
    this.input = byId('question');
    this.button = byId('sendButton');
    this.hint = byId('composerHint');
    this.busy = false;

    this.form.addEventListener('submit', (event) => {
      event.preventDefault();
      if (this.busy) {
        onStop();
        return;
      }
      const question = this.input.value.trim();
      if (!question) return;
      this.input.value = '';
      this.render();
      onAsk(question, this.mode);
    });
    this.input.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
      event.preventDefault();
      if (!this.busy) this.form.requestSubmit();
    });
    this.input.addEventListener('input', () => this.render());
    this.form.addEventListener('change', () => this.render());
    onLanguage(() => this.render());
  }

  get mode() {
    return new FormData(this.form).get('mode');
  }

  setBusy(busy) {
    this.busy = busy;
    this.render();
  }

  /** Give a question back, unless something else was already being written. */
  restore(question) {
    if (!this.input.value) this.input.value = question;
    this.render();
    this.focus();
  }

  focus() {
    this.input.focus();
  }

  render() {
    const hybrid = this.mode === 'hybrid';
    this.input.placeholder = t(hybrid ? 'placeholderHybrid' : 'placeholderDocs');
    this.hint.textContent = hybrid ? t('hintHybrid') : isLocal() ? t('hintDocs') : '';
    const label = t(this.busy ? 'stop' : 'send');
    this.button.setAttribute('aria-label', label);
    this.button.title = label;
    this.button.disabled = !this.busy && !this.input.value.trim();
    this.button.replaceChildren(icon(this.busy ? 'stop' : 'send'));
  }
}
