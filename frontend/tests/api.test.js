import assert from 'node:assert/strict';
import { afterEach, test } from 'node:test';

import { ask, listDocuments } from '../js/api.js';

const realFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = realFetch;
});

const answer = (body, init) => {
  globalThis.fetch = async () => new Response(body, init);
};

async function collect(events) {
  const seen = [];
  for await (const { event } of events) seen.push(event);
  return seen;
}

const choice = { provider: 'ollama', model: '' };
const askSomething = (chosen = choice) => ask('¿?', { sessionId: 's', mode: 'docs', choice: chosen });

test('an error of the server keeps its code', async () => {
  answer('{"error":"model_missing","detail":"..."}', { status: 503 });
  await assert.rejects(listDocuments(), { code: 'model_missing' });
});

test('an error without JSON is an internal one', async () => {
  answer('<h1>Bad gateway</h1>', { status: 502 });
  await assert.rejects(listDocuments(), { code: 'internal' });
});

test('a server that is not there is offline', async () => {
  globalThis.fetch = async () => {
    throw new TypeError('Failed to fetch');
  };
  await assert.rejects(listDocuments(), { code: 'offline' });
});

test('an answer that ends without its last event was interrupted', async () => {
  answer('event: token\ndata: {"text":"a"}\n\n');
  await assert.rejects(collect(askSomething()), { code: 'interrupted' });
  answer('event: token\ndata: {"text":"a"}\n\nevent: done\ndata: {}\n\n');
  assert.deepEqual(await collect(askSomething()), ['token', 'done']);
});

test('an error in the middle of the answer keeps its code', async () => {
  answer('event: error\ndata: {"error":"model_failed","detail":""}\n\n');
  await assert.rejects(collect(askSomething()), { code: 'model_failed' });
});

test('the question says who has to answer it', async () => {
  const sent = [];
  globalThis.fetch = async (path, { body }) => {
    sent.push(JSON.parse(body));
    return new Response('event: done\ndata: {}\n\n');
  };
  await collect(askSomething());
  await collect(askSomething({ provider: 'deepseek', model: 'deepseek-flash' }));
  assert.deepEqual(
    sent.map(({ provider, model }) => [provider, model]),
    [
      ['ollama', undefined],
      ['deepseek', 'deepseek-flash'],
    ],
  );
});
