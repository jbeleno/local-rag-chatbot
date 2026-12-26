import { getHealthInfo } from './health.js';
import { hasText, t } from './i18n.js';

/** Turn an error code of the API into a sentence. Unknown codes get the general one. */
export function errorText(code) {
  const key = `error_${code}`;
  const { llm_model: model, max_upload_mb: mb } = getHealthInfo();
  return t(hasText(key) ? key : 'error_internal', { model, mb });
}
