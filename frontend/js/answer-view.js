import { announce } from './notify.js';
import { el, iconButton } from './dom.js';
import { errorText, needsSettings } from './errors.js';
import { formatDate, formatNumber, t } from './i18n.js';
import { renderMarkdown } from './markdown-view.js';

const COPIED_MS = 1500;

/** An answer in any of its moments: searching, reading, writing, done, stopped or error. */
export class AnswerView {
  constructor(answer, { onOpenSource, onRetry, onSettings }) {
    this.answer = {
      phase: 'done',
      text: '',
      citations: [],
      web: [],
      closest: [],
      unsupported: [],
      reading: [],
      ...answer,
    };
    this.onOpenSource = onOpenSource;
    this.onRetry = onRetry;
    this.onSettings = onSettings;
    this.body = el('div', { class: 'answer-body' });
    this.extra = el('div');
    this.element = el('article', { class: 'answer' }, this.body, this.extra);
    this.render();
  }

  update(changes) {
    Object.assign(this.answer, changes);
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => {
      this.frame = 0;
      this.render();
    });
  }

  render() {
    const { phase, text } = this.answer;
    const busy = ['searching', 'reading', 'writing'].includes(phase);
    this.element.setAttribute('aria-busy', String(busy));
    this.body.replaceChildren(
      ...(text ? renderMarkdown(text, (number) => this.cite(number)) : []),
    );
    this.extra.replaceChildren(...(busy ? [this.progress()] : this.details()).filter(Boolean));
  }

  progress() {
    const { phase, reading } = this.answer;
    if (phase === 'writing') return null;
    const label = phase === 'reading' ? t('reading', { names: names(reading) }) : t('searching');
    const dots = el('span', { class: 'dots', 'aria-hidden': 'true' }, el('i'), el('i'), el('i'));
    return el('p', { class: 'answer-status' }, dots, label);
  }

  details() {
    const { text, phase, error, found, usage } = this.answer;
    return [
      phase === 'stopped' ? el('p', { class: 'answer-status' }, t('stopped')) : null,
      usage?.is_cut ? el('p', { class: 'note' }, t('cut')) : null,
      this.warning(),
      this.sourceList(t('sources'), this.answer.citations.map((c) => this.documentSource(c))),
      this.sourceList(t('webSources'), this.answer.web.map(webSource)),
      this.sourceList(t(found ? 'read' : 'closest'), this.answer.closest.map((c) => this.documentSource(c))),
      phase === 'error' ? this.errorNote(error) : null,
      text ? this.foot() : null,
    ];
  }

  cite(number) {
    const citation = this.answer.citations.find((c) => c.number === number);
    if (citation) {
      const label = t('openSource', { n: number, name: sourceName(citation) });
      const disabled = citation.chunk_id === null;
      const props = { type: 'button', class: 'cite', 'aria-label': label, title: label, disabled };
      return el('button', { ...props, onclick: (e) => this.open(citation, e) }, String(number));
    }
    const web = this.answer.web.find((result) => result.number === number);
    return web ? el('a', { class: 'cite', title: web.title, ...external(web.url) }, String(number)) : null;
  }

  documentSource(citation) {
    const place = [citation.section, citation.page && t('page', { n: citation.page })];
    const detail = place.filter(Boolean).join(' · ');
    const content = [
      citation.number && el('span', { class: 'cite', 'aria-hidden': 'true' }, String(citation.number)),
      el('span', { class: 'source-name' }, sourceName(citation), el('small', {}, detail && `  ${detail}`)),
      el('span', { class: 'source-quote' }, citation.quote),
    ];
    if (citation.chunk_id === null) return el('div', { class: 'source' }, content);
    const onclick = (event) => this.open(citation, event);
    return el('button', { type: 'button', class: 'source', onclick }, content);
  }

  sourceList(title, items) {
    if (!items.length) return null;
    const list = el('ul', { role: 'list' }, items.map((item) => el('li', {}, item)));
    return el('section', { class: 'sources' }, el('h2', {}, title), list);
  }

  open(citation, event) {
    this.onOpenSource(citation, event.currentTarget);
  }

  warning() {
    const { unsupported } = this.answer;
    if (!unsupported.length) return null;
    const key = unsupported.length > 1 ? 'unsupportedMany' : 'unsupported';
    return el('p', { class: 'note' }, t(key, { figures: unsupported.join(', ') }));
  }

  errorNote(code) {
    const retry = el('button', { type: 'button', class: 'button', onclick: this.onRetry }, t('retry'));
    const props = { type: 'button', class: 'button', onclick: this.onSettings };
    const settings = needsSettings(code) && el('button', props, t('openProviders'));
    return el(
      'div',
      { class: 'note', 'data-tone': 'error', role: 'alert' },
      errorText(code, this.answer.asked),
      el('div', { class: 'note-actions' }, retry, settings),
    );
  }

  foot() {
    // Over plain http from another device, the browser offers no clipboard
    const copy = navigator.clipboard && iconButton('copy', t('copy'), () => this.copy(copy));
    const { createdAt, answeredBy, usage } = this.answer;
    const facts = [formatDate(createdAt), writtenBy(answeredBy), spent(usage)].filter(Boolean);
    return el('div', { class: 'answer-foot' }, copy, el('p', {}, facts.join(' · ')));
  }

  async copy(button) {
    const plain = this.answer.text.replace(/\s*\[\d{1,2}\]/g, '');
    try {
      await navigator.clipboard.writeText(plain);
      const use = button.querySelector('use');
      use.setAttribute('href', '#i-check');
      setTimeout(() => use.setAttribute('href', '#i-copy'), COPIED_MS);
      announce(t('copied'));
    } catch {
      announce(t('copyFailed'));
    }
  }
}

function writtenBy(responder) {
  if (!responder) return '';
  const where = [responder.name, responder.sends_to].filter(Boolean).join(', ');
  return t('answeredBy', { model: responder.model, where });
}

function spent(usage) {
  if (!usage || usage.output_tokens === null) return '';
  const [read, written] = [usage.input_tokens ?? 0, usage.output_tokens].map(formatNumber);
  const tokens = t('tokens', { read, written });
  return usage.cost ? `${tokens} · ${t('cost', { credits: formatNumber(usage.cost) })}` : tokens;
}

const sourceName = (citation) => citation.filename ?? t('sourceDeleted');
const external = (href) => ({ href, target: '_blank', rel: 'noopener noreferrer' });

function names(filenames) {
  const unique = [...new Set(filenames)];
  return unique.length > 2 ? `${unique.slice(0, 2).join(', ')}…` : unique.join(', ');
}

function webSource(result) {
  return el(
    'a',
    { class: 'source', ...external(result.url) },
    el('span', { class: 'cite', 'aria-hidden': 'true' }, String(result.number)),
    el('span', { class: 'source-name' }, result.title),
    el('span', { class: 'source-quote' }, result.snippet),
  );
}
