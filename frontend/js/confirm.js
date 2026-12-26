import { byId, el } from './dom.js';

/** Ask before something that matters. Resolves to true only if the user accepts. */
export function confirm({ title, text, action, isDangerous = false }) {
  const dialog = byId('confirmDialog');
  const button = byId('confirmButton');
  byId('confirmTitle').textContent = title;
  byId('confirmText').replaceChildren(...[text].flat().map((paragraph) => el('p', {}, paragraph)));
  button.textContent = action;
  button.className = `button ${isDangerous ? 'button-danger' : 'button-primary'}`;
  dialog.returnValue = 'cancel';
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener('close', () => resolve(dialog.returnValue === 'confirm'), {
      once: true,
    });
  });
}
