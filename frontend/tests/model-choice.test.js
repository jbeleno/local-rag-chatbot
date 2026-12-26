import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';

const storage = new Map();
globalThis.localStorage = {
  getItem: (key) => storage.get(key) ?? null,
  setItem: (key, value) => storage.set(key, value),
};
globalThis.document = new EventTarget();
globalThis.location = { hostname: 'localhost' };

const RECEIVERS = { deepseek: 'api.deepseek.com', ollama: null };
let waits = {};
globalThis.fetch = async (path) => {
  const [, provider, model] = path.match(/providers\/(\w+)(?:\?model=(.+))?$/);
  await waits[provider];
  const name = { deepseek: 'DeepSeek', ollama: 'Ollama' }[provider];
  return Response.json({
    id: provider,
    name,
    model: model ?? 'usual',
    sends_to: RECEIVERS[provider],
    is_accepted: false,
  });
};

const { choose, getChoice, receiver, recentModels, staysHere } = await import('../js/model-choice.js');

beforeEach(() => {
  waits = {};
});

test('the receiver is the one of the chosen model', async () => {
  await choose('ollama', 'qwen');
  assert.deepEqual([staysHere(), receiver()], [true, '']);
  await choose('deepseek', 'flash');
  assert.deepEqual([staysHere(), receiver()], [false, 'DeepSeek (api.deepseek.com)']);
});

test('while the server answers, nothing is said to stay on this computer', async () => {
  await choose('ollama', 'qwen');
  const chosen = choose('deepseek', 'flash');
  assert.deepEqual(getChoice(), { provider: 'deepseek', model: 'flash' });
  assert.equal(staysHere(), false);
  await chosen;
});

test('a late answer about another model does not replace the last choice', async () => {
  let release;
  waits.ollama = new Promise((resolve) => (release = resolve));
  const late = choose('ollama', 'qwen');
  await choose('deepseek', 'flash');
  release();
  await late;
  assert.equal(staysHere(), false);
  assert.equal(receiver(), 'DeepSeek (api.deepseek.com)');
});

test('from another device nothing is said to stay on this computer', async () => {
  await choose('ollama', 'qwen');
  globalThis.location.hostname = '192.168.1.20';
  assert.equal(staysHere(), false);
  globalThis.location.hostname = 'localhost';
});

test('the last models of each provider are remembered', async () => {
  for (const model of ['a', 'b', 'a', 'c', 'd']) await choose('deepseek', model);
  assert.deepEqual(recentModels('deepseek'), ['d', 'c', 'a']);
  assert.deepEqual(JSON.parse(storage.get('models')).choice, { provider: 'deepseek', model: 'd' });
});
