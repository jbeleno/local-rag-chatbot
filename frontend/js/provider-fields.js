import { el } from './dom.js';
import { t } from './i18n.js';

const LONG_LIST = 40;
const PLAIN = { class: 'input', autocomplete: 'off', spellcheck: 'false' };

export function addressField(address, onSave) {
  const props = { id: 'providerAddress', type: 'url', value: address, placeholder: 'https://…/v1' };
  const input = el('input', { ...PLAIN, ...props });
  const save = el('button', { class: 'button', type: 'submit' }, t('save'));
  return el(
    'form',
    { class: 'field', onsubmit: submit(() => onSave(input.value.trim() || null)) },
    el('label', { for: 'providerAddress' }, t('address')),
    el('div', { class: 'field-row' }, input, save),
    help(t('addressHelp')),
  );
}

/** A list to choose from; if it is long or there is none, a box to write in. */
export function modelField(models, chosen, onChoose) {
  const props = { id: 'providerModel', onchange: (event) => onChoose(event.target.value.trim()) };
  const field = el('div', { class: 'field' }, el('label', { for: 'providerModel' }, t('model')));
  if (!models.length || models.length > LONG_LIST) {
    const input = { ...PLAIN, ...props, type: 'text', value: chosen, list: 'providerModels' };
    const suggestions = models.map(({ id }) => el('option', { value: id }));
    field.append(el('input', input), el('datalist', { id: 'providerModels' }, suggestions));
    return field;
  }
  const isListed = !chosen || models.some(({ id }) => id === chosen);
  const options = isListed ? models : [{ id: chosen, name: chosen }, ...models];
  const option = ({ id, name }) => el('option', { value: id, selected: id === chosen }, name);
  field.append(el('select', { class: 'input', ...props }, options.map(option)));
  return field;
}

/** The key of a provider: it can be written, changed or deleted, but never read. */
export function keyField({ id, key, keys_url: keysUrl, name }, { hasKeychain, onSave, onDelete }) {
  const field = el('form', { class: 'field' });
  if (key.is_fixed) field.append(label(), el('p', {}, saved(key)), help(t('keyFixed')));
  else if (key.is_saved) showSaved();
  else showInput();
  return field;

  function showSaved() {
    const change = el(
      'button',
      { type: 'button', class: 'button', onclick: () => showInput(true) },
      t('change'),
    );
    const remove = el('button', { type: 'button', class: 'button', onclick: onDelete }, t('delete'));
    field.replaceChildren(
      label(),
      el('div', { class: 'field-row' }, el('p', { class: 'field-value' }, saved(key)), change, remove),
    );
  }

  function showInput(takeFocus = false) {
    if (!hasKeychain) {
      field.replaceChildren(
        label(),
        help(t('noKeychain', { variable: `PROVIDER_KEYS__${id.toUpperCase()}` })),
      );
      return;
    }
    const input = el('input', {
      class: 'input',
      id: 'providerKey',
      type: 'password',
      autocomplete: 'off',
      spellcheck: 'false',
    });
    field.onsubmit = (event) => {
      event.preventDefault();
      if (input.value.trim()) onSave(input.value);
    };
    field.replaceChildren(
      label('providerKey'),
      el(
        'div',
        { class: 'field-row' },
        input,
        el('button', { type: 'submit', class: 'button' }, t('save')),
      ),
      help(
        t('keyHelp'),
        keysUrl &&
          el(
            'a',
            { href: keysUrl, target: '_blank', rel: 'noopener noreferrer' },
            t('getKey', { name }),
          ),
      ),
    );
    if (takeFocus) input.focus();
  }

  function label(input) {
    const text = t(key.need === 'optional' ? 'keyOptional' : 'key');
    return input ? el('label', { for: input }, text) : el('p', { class: 'field-label' }, text);
  }
}

const help = (...content) => el('p', { class: 'field-help' }, content);
const saved = (key) => (key.ends_in ? t('keyEndsIn', { end: key.ends_in }) : t('keyIsSaved'));

const submit = (action) => (event) => {
  event.preventDefault();
  action();
};
