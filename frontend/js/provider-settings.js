import * as api from './api.js';
import { byId, el } from './dom.js';
import { errorText } from './errors.js';
import { formatNumber, onLanguage, t } from './i18n.js';
import { choose, getChoice, providerName, recentModels, refreshChoice } from './model-choice.js';
import { addressField, keyField, modelField } from './provider-fields.js';

/** Where a provider is configured: its address, its key, its model and what it receives. */
export class ProviderSettings {
  constructor({ onChosen }) {
    this.dialog = byId('providerDialog');
    this.body = byId('providerBody');
    this.select = byId('providerSelect');
    this.status = byId('providerStatus');
    this.onChosen = onChosen;
    this.providers = [];

    this.select.addEventListener('change', () => this.show(this.select.value));
    byId('providerClose').addEventListener('click', () => this.dialog.close());
    byId('providerUse').addEventListener('click', () => this.use());
    byId('providerTest').addEventListener('click', () => this.test());
    this.dialog.addEventListener('close', refreshChoice);
    onLanguage(() => this.dialog.open && this.render());
  }

  get provider() {
    return this.providers.find((p) => p.id === this.current);
  }

  async open(providerId = getChoice().provider) {
    try {
      const { providers, has_keychain: hasKeychain } = await api.listProviders();
      Object.assign(this, { providers, hasKeychain });
    } catch (error) {
      this.providers = [];
      this.say(errorText(error.code), 'error');
    }
    this.dialog.showModal();
    if (this.providers.length) this.show(providerId);
  }

  show(providerId) {
    const choice = getChoice();
    this.current = providerId;
    this.models = null;
    this.model =
      choice.provider === providerId && choice.model
        ? choice.model
        : (recentModels(providerId)[0] ?? this.provider.model);
    this.say('');
    this.render();
    return this.loadModels();
  }

  /** The list is asked to the provider. Without it, the name can still be written. */
  async loadModels() {
    const { id, key, address } = this.provider;
    if (!address || (key.need === 'required' && !key.is_saved)) return;
    try {
      const models = await api.listModels(id);
      if (id !== this.current) return;
      this.models = models;
      if (!this.model) this.model = models[0]?.id ?? '';
      this.renderModel();
    } catch (error) {
      if (id === this.current) this.fail(error);
    }
  }

  render() {
    const option = (p) =>
      el('option', { value: p.id, selected: p.id === this.current }, providerName(p));
    const groups = [
      ['ownServers', this.providers.filter((p) => p.key.need !== 'required' && p.id !== 'custom')],
      ['withYourKey', this.providers.filter((p) => p.key.need === 'required')],
      ['others', this.providers.filter((p) => p.id === 'custom')],
    ];
    this.select.replaceChildren(
      ...groups.map(([label, members]) => el('optgroup', { label: t(label) }, members.map(option))),
    );
    this.modelField = el('div');
    this.body.replaceChildren(
      ...[this.addressField(), this.keyField(), this.modelField, this.privacy()].filter(Boolean),
    );
    this.renderModel();
  }

  addressField() {
    if (!this.provider.has_own_address) return null;
    const save = (address) => this.change(() => api.saveAddress(this.current, address));
    return addressField(this.provider.address, save);
  }

  keyField() {
    if (this.provider.key.need === 'none') return null;
    return keyField(this.provider, {
      hasKeychain: this.hasKeychain,
      onSave: (key) => this.change(() => api.saveKey(this.current, key), 'keySaved'),
      onDelete: () => this.change(() => api.deleteKey(this.current), 'keyDeleted'),
    });
  }

  renderModel() {
    const field = modelField(this.models ?? [], this.model, (model) => (this.model = model));
    this.modelField.replaceWith(field);
    this.modelField = field;
  }

  privacy() {
    const { sends_to: sendsTo, is_accepted: isAccepted, address } = this.provider;
    if (!address) return null;
    if (!sendsTo) return el('p', { class: 'field-help' }, t('staysInServer'));
    const withdraw = () => this.change(() => api.withdrawProvider(this.current));
    return el(
      'p',
      { class: 'field-help' },
      t('sendsWhat', { who: sendsTo }),
      isAccepted && el('button', { type: 'button', class: 'link', onclick: withdraw }, t('withdraw')),
    );
  }

  /** Save something, show how the provider is now and load its models again. */
  async change(save, message) {
    this.say('');
    try {
      const updated = await save();
      this.providers = this.providers.map((p) => (p.id === updated.id ? updated : p));
      this.models = null;
      this.render();
      if (message) this.say(t(message));
      await this.loadModels();
    } catch (error) {
      this.fail(error);
    }
  }

  async test() {
    this.say(t('testing'));
    byId('providerTest').disabled = true;
    const tested = this.current;
    try {
      const usage = await api.testProvider(tested, this.model);
      const spent = (usage?.input_tokens ?? 0) + (usage?.output_tokens ?? 0);
      const text = spent ? t('testWorksTokens', { tokens: formatNumber(spent) }) : t('testWorks');
      if (tested === this.current) this.say(text, 'good');
    } catch (error) {
      if (tested === this.current) this.fail(error);
    } finally {
      byId('providerTest').disabled = false;
    }
  }

  async use() {
    if (!this.model) {
      this.say(t('chooseModelFirst'), 'error');
      byId('providerModel')?.focus();
      return;
    }
    await choose(this.current, this.model);
    this.dialog.close();
    this.onChosen();
  }

  fail(error) {
    this.say(errorText(error.code, { name: providerName(this.provider), model: this.model }), 'error');
  }

  say(text, tone = '') {
    this.status.textContent = text;
    this.status.dataset.tone = tone;
  }
}
