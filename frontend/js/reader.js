import { originalUrl, readDocument } from './api.js';
import { byId, el } from './dom.js';
import { errorText } from './errors.js';
import { onLanguage, t } from './i18n.js';

const coversScreen = matchMedia('(max-width: 800px)');
const DOWNLOAD_ONLY = /\.docx$/i;

/** Shows the text of a document and marks the sentence that an answer cites. */
export class Reader {
  constructor() {
    this.panel = byId('reader');
    this.title = byId('readerTitle');
    this.meta = byId('readerMeta');
    this.text = byId('readerText');
    this.shown = null;
    byId('readerClose').addEventListener('click', () => this.close());
    coversScreen.addEventListener('change', () => this.coverMain());
    onLanguage(() => this.shown && this.renderMeta());
  }

  get isOpen() {
    return !this.panel.hidden;
  }

  /** `source` has `document_id`, `version` and, for a citation, `chunk_id`, `page` and `quote`. */
  async open(source, trigger) {
    this.trigger?.removeAttribute('aria-expanded');
    this.trigger = trigger;
    trigger?.setAttribute('aria-expanded', 'true');
    this.source = source;
    this.shown = null;
    this.panel.hidden = false;
    byId('app').dataset.reader = 'open';
    this.coverMain();
    this.title.textContent = source.filename;
    this.meta.replaceChildren(t('loading'));
    this.text.replaceChildren();
    this.title.focus();
    try {
      const shown = await readDocument(source.document_id, source.version);
      if (this.source !== source) return;
      this.shown = shown;
      this.renderMeta();
      this.renderText();
    } catch (error) {
      if (this.source === source) this.meta.replaceChildren(errorText(error.code));
    }
  }

  close() {
    if (!this.isOpen) return;
    this.panel.hidden = true;
    this.coverMain();
    delete byId('app').dataset.reader;
    this.source = null;
    this.trigger?.removeAttribute('aria-expanded');
    if (this.trigger?.isConnected) this.trigger.focus();
    else byId('question').focus();
    this.trigger = null;
  }

  /** On a phone the reader hides the conversation: the keyboard must not reach it either. */
  coverMain() {
    byId('main').inert = this.isOpen && coversScreen.matches;
  }

  closeIfShowing(documentId) {
    if (this.source?.document_id === documentId) this.close();
  }

  renderMeta() {
    const { document_id: id, version, filename } = this.shown;
    const { page, latest } = this.source;
    const label = t(DOWNLOAD_ONLY.test(filename) ? 'downloadOriginal' : 'openOriginal');
    const parts = [
      page && el('span', {}, t('page', { n: page })),
      latest > version && el('span', {}, t('oldVersion', { n: version })),
      el('a', { href: originalUrl(id, version, page), target: '_blank', rel: 'noopener' }, label),
    ];
    this.meta.replaceChildren(...parts.filter(Boolean));
  }

  renderText() {
    let section = null;
    let page = null;
    const nodes = this.shown.chunks.map((chunk) => {
      const isCited = chunk.id === this.source.chunk_id;
      const node = el(
        'section',
        {},
        chunk.page && chunk.page !== page
          ? el('span', { class: 'reader-page' }, t('page', { n: chunk.page }))
          : null,
        chunk.section && chunk.section !== section
          ? el('h3', {}, chunk.section.split(' › ').pop())
          : null,
        el('p', {}, isCited ? marked(chunk.text, this.source.quote) : chunk.text),
      );
      section = chunk.section;
      page = chunk.page ?? page;
      return node;
    });
    this.text.replaceChildren(...nodes);
    this.text.scrollTop = 0;
    this.text.querySelector('mark')?.scrollIntoView({ block: 'center' });
  }
}

function marked(text, quote) {
  const start = quote ? text.indexOf(quote) : -1;
  if (start < 0) return el('mark', {}, text);
  const end = start + quote.length;
  return [text.slice(0, start), el('mark', {}, quote), text.slice(end)];
}
