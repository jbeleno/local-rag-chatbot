import assert from 'node:assert/strict';
import { test } from 'node:test';

import { readEvents } from '../js/sse.js';

async function collect(...chunks) {
  const events = [];
  const stream = ReadableStream.from(chunks.map((chunk) => Buffer.from(chunk)));
  for await (const event of readEvents(stream)) events.push(event);
  return events;
}

test('an event split between chunks arrives whole', async () => {
  const events = await collect('event: tok', 'en\ndata: {"text":"ho', 'la"}\n\nevent: done\r\ndata: 1\r\n\r\n');
  assert.deepEqual(events, [
    { event: 'token', data: { text: 'hola' } },
    { event: 'done', data: 1 },
  ]);
});

test('a letter with accent split in two chunks is not broken', async () => {
  const bytes = Buffer.from('data: "ñ"\n\n');
  const events = await collect(bytes.subarray(0, 8), bytes.subarray(8));
  assert.deepEqual(events, [{ event: 'message', data: 'ñ' }]);
});

test('keep-alive comments and an unfinished event are ignored', async () => {
  assert.deepEqual(await collect(': ping\n\n', 'event: token\ndata: {"te'), []);
});
