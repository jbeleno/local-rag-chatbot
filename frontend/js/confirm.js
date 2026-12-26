import { byId } from './dom.js';

/** Ask before deleting. Resolves to true only if the user accepts. */
export function confirmDelete({ title, text, action }) {
  const dialog = byId('confirmDialog');
  byId('confirmTitle').textContent = title;
  byId('confirmText').textContent = text;
  byId('confirmButton').textContent = action;
  dialog.returnValue = 'cancel';
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener('close', () => resolve(dialog.returnValue === 'confirm'), {
      once: true,
    });
  });
}
