import { listModels, listProviders } from './api.js';
import { byId, el, icon } from './dom.js';
import { onLanguage, t } from './i18n.js';
import {
  choose,
  getChoice,
  getChoiceInfo,
  onChoice,
  providerName,
  recentModels,
} from './model-choice.js';

/** The button next to the box and its list: two touches to change who answers. */
export class ModelMenu {
  constructor({ onSettings, onChosen }) {
    this.button = byId('modelButton');
    this.menu = byId('modelMenu');
    this.onSettings = onSettings;
    this.onChosen = onChosen;
    // Models found in the servers of this computer, by provider
    this.found = {};
    this.providers = [];

    this.button.addEventListener('click', () => (this.isOpen ? this.close() : this.open()));
    this.menu.addEventListener('keydown', (event) => this.handleKey(event));
    document.addEventListener('pointerdown', (event) => {
      if (this.isOpen && !event.target.closest('#modelMenu, #modelButton')) this.close(false);
    });
    this.menu.addEventListener('focusout', (event) => {
      if (event.relatedTarget && !this.menu.contains(event.relatedTarget)) this.close(false);
    });
    onChoice(() => this.renderButton());
    onLanguage(() => this.renderButton());
  }

  get isOpen() {
    return !this.menu.hidden;
  }

  async open() {
    this.isSearching = true;
    this.menu.hidden = false;
    this.button.setAttribute('aria-expanded', 'true');
    this.render();
    this.focusItem((items) => items.find((item) => item.ariaChecked === 'true') ?? items[0]);
    this.providers = (await listProviders().catch(() => ({ providers: [] }))).providers;
    this.render();
    await Promise.all(this.providers.filter((p) => p.sends_to === null).map((p) => this.search(p)));
    this.isSearching = false;
    this.render();
  }

  close(returnFocus = true) {
    this.menu.hidden = true;
    this.button.setAttribute('aria-expanded', 'false');
    if (returnFocus) this.button.focus();
  }

  async search(provider) {
    this.found[provider.id] = await listModels(provider.id).catch(() => []);
    this.render();
  }

  render() {
    if (!this.isOpen) return;
    const key = document.activeElement?.dataset.key;
    const options = this.options();
    const here = options.filter((option) => !option.sendsTo);
    const outside = options.filter((option) => option.sendsTo);
    this.menu.replaceChildren(
      this.group('modelsHere', here, this.isSearching ? t('searchingModels') : t('noModelsHere')),
      this.group('modelsOutside', outside, t('noModelsOutside')),
      el(
        'button',
        {
          type: 'button',
          role: 'menuitem',
          class: 'model-item model-more',
          tabindex: -1,
          'data-key': 'settings',
          onclick: () => this.openSettings(),
        },
        icon('settings'),
        t('openProviders'),
      ),
    );
    if (key) this.focusItem((items) => items.find((item) => item.dataset.key === key) ?? items[0]);
  }

  /** The models of this computer, and the ones used before of each provider that is ready. */
  options() {
    const options = this.providers.flatMap((provider) => {
      const found = this.found[provider.id] ?? [];
      const isReady = provider.key.is_saved || provider.key.need !== 'required';
      const known =
        provider.sends_to && isReady
          ? [...recentModels(provider.id), provider.model].filter(Boolean)
          : [];
      const models = [
        ...found,
        ...[...new Set(known)].map((id) => ({ id, sends_to: provider.sends_to })),
      ];
      return models.map((model) => ({
        provider: provider.id,
        name: providerName(provider),
        model: model.id,
        sendsTo: model.sends_to,
      }));
    });
    const { provider, model } = getChoice();
    const info = getChoiceInfo();
    if (info && model && !options.some((o) => o.provider === provider && o.model === model)) {
      options.unshift({ provider, model, name: providerName(info), sendsTo: info.sends_to });
    }
    return options;
  }

  group(title, options, empty) {
    const items = options.map((option) => this.item(option));
    return el(
      'div',
      { role: 'group', 'aria-label': t(title) },
      el('p', { class: 'model-group', 'aria-hidden': 'true' }, t(title)),
      items.length ? items : el('p', { class: 'model-empty' }, empty),
    );
  }

  item({ provider, model, name }) {
    const choice = getChoice();
    const isChosen = choice.provider === provider && choice.model === model;
    const props = {
      type: 'button',
      role: 'menuitemradio',
      'aria-checked': String(isChosen),
      class: 'model-item',
      tabindex: -1,
    };
    return el(
      'button',
      { ...props, 'data-key': `${provider} ${model}`, onclick: () => this.pick(provider, model) },
      el('span', { class: 'model-check' }, isChosen && icon('check')),
      el('span', { class: 'model-name' }, model),
      el('span', { class: 'model-provider' }, name),
    );
  }

  async pick(provider, model) {
    this.close(false);
    await choose(provider, model);
    this.onChosen();
  }

  openSettings() {
    this.close();
    this.onSettings();
  }

  focusItem(find) {
    const items = [...this.menu.querySelectorAll('[role^="menuitem"]')];
    find(items)?.focus();
  }

  handleKey(event) {
    const steps = { ArrowDown: 1, ArrowUp: -1 };
    if (event.key === 'Escape') {
      event.stopPropagation();
      this.close();
    } else if (event.key in steps || event.key === 'Home' || event.key === 'End') {
      event.preventDefault();
      this.focusItem((items) => {
        if (event.key === 'Home') return items[0];
        if (event.key === 'End') return items.at(-1);
        return items.at((items.indexOf(document.activeElement) + steps[event.key]) % items.length);
      });
    }
  }

  renderButton() {
    const { model } = getChoice();
    const label = model || t('chooseModel');
    this.button.replaceChildren(el('span', {}, label), icon('chevron'));
    this.button.setAttribute('aria-label', t('answersWith', { model: label }));
  }
}
