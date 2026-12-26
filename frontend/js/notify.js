import { byId, el } from './dom.js';

const TOAST_MS = 5000;

/** Short notice on screen, also read aloud by screen readers. */
export function toast(message) {
  const node = el('div', { class: 'toast' }, message);
  byId('toasts').append(node);
  setTimeout(() => node.remove(), TOAST_MS);
}

/** Only for screen readers. */
export function announce(message) {
  byId('announcer').textContent = message;
}
