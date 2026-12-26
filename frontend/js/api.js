import { readEvents } from './sse.js';

/** The server answered with an error. `code` is what the interface translates. */
export class ApiError extends Error {
  constructor(code, detail) {
    super(detail);
    this.code = code;
  }
}

async function request(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new ApiError('offline', error.message);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(body.error ?? 'internal', String(body.detail ?? response.status));
  }
  return response;
}

const json = async (path, options) => (await request(path, options)).json();
const remove = (path) => json(path, { method: 'DELETE' });
const id = encodeURIComponent;
const withBody = (method, body) => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

export const getHealth = () => json('/health', { signal: AbortSignal.timeout(8000) });

export const listDocuments = async () => (await json('/api/documents/list')).documents;
export const deleteDocument = (documentId) => remove(`/api/documents/${id(documentId)}`);
export const readDocument = (documentId, version) =>
  json(`/api/documents/${id(documentId)}/text${version ? `?version=${version}` : ''}`);
export const originalUrl = (documentId, version, page) =>
  `/api/documents/${id(documentId)}/file?version=${version}${page ? `#page=${page}` : ''}`;

export function uploadDocument(file) {
  const body = new FormData();
  body.append('file', file);
  return json('/api/documents/upload', { method: 'POST', body });
}

export const listChats = async () => (await json('/api/chat/sessions?limit=200')).sessions;
export const getMessages = async (sessionId) =>
  (await json(`/api/chat/history/${id(sessionId)}`)).messages;
export const deleteChat = (sessionId) => remove(`/api/chat/history/${id(sessionId)}`);

const provider = (providerId) => `/api/providers/${id(providerId)}`;
export const listProviders = () => json('/api/providers');
export const getProvider = (providerId, model) =>
  json(`${provider(providerId)}${model ? `?model=${id(model)}` : ''}`);
export const listModels = async (providerId) => (await json(`${provider(providerId)}/models`)).models;
export const testProvider = (providerId, model) =>
  json(`${provider(providerId)}/test`, withBody('POST', { model: model || null }));
export const saveKey = (providerId, key) => json(`${provider(providerId)}/key`, withBody('PUT', { key }));
export const deleteKey = (providerId) => remove(`${provider(providerId)}/key`);
export const saveAddress = (providerId, address) =>
  json(`${provider(providerId)}/address`, withBody('PUT', { address }));
export const acceptProvider = (providerId, model, sendsTo) =>
  json(`${provider(providerId)}/consent`, withBody('PUT', { model, sends_to: sendsTo }));
export const withdrawProvider = (providerId) => remove(`${provider(providerId)}/consent`);

/** Ask and receive events: `sources`, `token` and `done`. Abort `signal` to stop the answer. */
export async function* ask(question, { sessionId, mode, choice, signal }) {
  const body = { query: question, session_id: sessionId, mode, provider: choice.provider };
  if (choice.model) body.model = choice.model;
  const response = await request('/api/chat/message/stream', { ...withBody('POST', body), signal });
  let finished = false;
  for await (const { event, data } of readEvents(response.body)) {
    if (event === 'error') throw new ApiError(data.error, data.detail);
    finished = event === 'done';
    yield { event, data };
  }
  if (!finished) throw new ApiError('interrupted', 'The answer ended before it was complete');
}
