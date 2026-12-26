import { getHealthInfo } from './health.js';
import { hasText, t } from './i18n.js';

/** Turn an error code of the API into a sentence. Unknown codes get the general one. */
export function errorText(code, { name = '', model = getHealthInfo().llm_model } = {}) {
  const key = `error_${code}`;
  const values = { name: name || t('theProvider'), model, mb: getHealthInfo().max_upload_mb };
  return t(hasText(key) ? key : 'error_internal', values);
}

/** With these, trying again changes nothing until another model, key or address is chosen. */
export const needsSettings = (code) =>
  [
    'model_unreachable',
    'model_missing',
    'key_missing',
    'key_rejected',
    'no_credit',
    'not_allowed',
    'model_unknown',
    'address_missing',
    'redirected',
    'not_compatible',
    'provider_unreachable',
  ].includes(code);
