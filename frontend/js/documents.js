import { deleteDocument, listDocuments, uploadDocument } from './api.js';
import { confirmDelete } from './confirm.js';
import { byId, el, iconButton } from './dom.js';
import { errorText } from './errors.js';
import { onLanguage, t } from './i18n.js';
import { toast } from './notify.js';

const POLL_MS = 700;
const isPending = (document) => ['queued', 'processing'].includes(document.status);

/** The library: upload, follow the indexing, open and delete. */
export class DocumentList {
  constructor({ onOpen, onChange }) {
    this.list = byId('documentList');
    this.count = byId('documentCount');
    this.documents = [];
    this.uploading = [];
    // Uploaded from this page and still being prepared
    this.awaited = new Set();
    this.handlers = { onOpen, onChange };
    this.timer = 0;
    this.setupPicker();
    onLanguage(() => this.render());
  }

  setupPicker() {
    const input = byId('fileInput');
    byId('uploadButton').addEventListener('click', () => input.click());
    input.addEventListener('change', () => {
      this.upload([...input.files]);
      input.value = '';
    });
    // Counts entries and exits because the event also fires on every child
    let depth = 0;
    const root = document.documentElement;
    const hasFiles = (event) => event.dataTransfer?.types.includes('Files');
    const track = (change) => (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      depth = Math.max(0, depth + change);
      byId('main').dataset.drop = t('dropHere');
      root.classList.toggle('dropping', depth > 0);
    };
    root.addEventListener('dragenter', track(1));
    root.addEventListener('dragleave', track(-1));
    root.addEventListener('dragover', (event) => hasFiles(event) && event.preventDefault());
    root.addEventListener('drop', (event) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      depth = 0;
      root.classList.remove('dropping');
      this.upload([...event.dataTransfer.files]);
    });
  }

  pick() {
    byId('fileInput').click();
  }

  async upload(files) {
    this.uploading.push(...files.map((file) => file.name));
    this.render();
    for (const file of files) {
      try {
        const result = await uploadDocument(file);
        if (result.status === 'unchanged') toast(t('documentUnchanged', { name: result.filename }));
        else this.awaited.add(result.document_id);
      } catch (error) {
        toast(`${file.name}: ${errorText(error.code)}`);
      }
      this.uploading.splice(this.uploading.indexOf(file.name), 1);
      await this.refresh();
    }
  }

  async refresh() {
    clearTimeout(this.timer);
    try {
      this.documents = await listDocuments();
    } catch {
      return; // The banner already says that the server is not there
    }
    this.announceFinished();
    this.render();
    this.handlers.onChange();
    if (this.documents.some(isPending)) this.timer = setTimeout(() => this.refresh(), POLL_MS);
  }

  announceFinished() {
    for (const document of this.documents) {
      if (isPending(document) || !this.awaited.delete(document.id)) continue;
      const { filename: name, version: n } = document;
      if (document.status === 'failed') toast(`${name}: ${errorText(document.error)}`);
      else toast(t(n > 1 ? 'documentUpdated' : 'documentReady', { name, n }));
    }
  }

  render() {
    this.count.textContent = this.documents.length || '';
    const rows = [
      ...this.uploading.map((name) => row(name, t('uploading'))),
      ...this.documents.map((document) => this.documentRow(document)),
    ];
    const empty = el('li', { class: 'side-empty' }, t('noDocuments'));
    this.list.replaceChildren(...(rows.length ? rows : [empty]));
  }

  documentRow(document) {
    const { filename, status, progress } = document;
    const canRead = document.chunks_count > 0;
    const bar = status === 'processing' ? el('progress', { class: 'row-progress', value: progress }) : null;
    return row(filename, detail(document), {
      tone: status === 'failed' ? 'error' : null,
      onclick: canRead ? () => this.handlers.onOpen(document) : null,
      after: [bar],
      action: iconButton('trash', t('deleteDocument', { name: filename }), () => this.remove(document)),
    });
  }

  async remove(document) {
    const accepted = await confirmDelete({
      title: t('deleteDocumentTitle', { name: document.filename }),
      text: t('deleteDocumentText'),
      action: t('delete'),
    });
    if (!accepted) return;
    try {
      await deleteDocument(document.id);
      toast(t('documentDeleted'));
    } catch (error) {
      toast(errorText(error.code));
    }
    await this.refresh();
  }
}

function detail(document) {
  if (document.status === 'queued') return t('queued');
  if (document.status === 'processing') return t('processing');
  if (document.status === 'failed') return errorText(document.error);
  const { pages, version } = document;
  const parts = [
    pages && t(pages === 1 ? 'onePage' : 'pages', { n: pages }),
    version > 1 && t('version', { n: version }),
  ];
  return parts.filter(Boolean).join(' · ') || document.filename.split('.').pop().toUpperCase();
}

function row(name, text, { tone, onclick, after = [], action } = {}) {
  const content = [
    el('span', { class: 'row-title', title: name }, name),
    el('span', { class: 'row-detail', 'data-tone': tone }, text),
    ...after,
  ];
  const main = onclick
    ? el('button', { type: 'button', class: 'row-main', onclick }, content)
    : el('div', { class: 'row-main' }, content);
  return el('li', { class: 'row' }, main, action);
}
