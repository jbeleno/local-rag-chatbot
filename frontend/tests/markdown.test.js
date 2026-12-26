import assert from 'node:assert/strict';
import { test } from 'node:test';

import { parseBlocks, parseInline } from '../js/markdown.js';

test('paragraphs, lists, headings and code', () => {
  const text = '## Pasos\n\nPrimero\nsegundo\n\n- uno\n- dos\n\n1. tres\n\n```\na < b\n```';
  assert.deepEqual(
    parseBlocks(text).map((block) => [block.type, block.items?.length ?? block.text]),
    [
      ['paragraph', 1],
      ['paragraph', 2],
      ['bullets', 2],
      ['numbers', 1],
      ['code', 'a < b'],
    ],
  );
});

test('a numbered list with blank lines between items is a single list', () => {
  assert.equal(parseBlocks('1. uno\n\n2. dos\n\n3. tres').length, 1);
});

test('citations, bold and code inside a line', () => {
  assert.deepEqual(parseInline('El **E-17** pide `reset` [2].'), [
    { type: 'text', text: 'El ' },
    { type: 'strong', text: 'E-17' },
    { type: 'text', text: ' pide ' },
    { type: 'code', text: 'reset' },
    { type: 'text', text: ' ' },
    { type: 'cite', number: 2 },
    { type: 'text', text: '.' },
  ]);
});

test('HTML and links from a document stay as plain text', () => {
  const text = '<img src=x onerror=alert(1)> [pulsa](javascript:alert(1))';
  assert.deepEqual(parseInline(text), [{ type: 'text', text }]);
});

test('an unfinished mark does not hide the text that is arriving', () => {
  assert.deepEqual(parseInline('Son **30 d'), [{ type: 'text', text: 'Son **30 d' }]);
  assert.equal(parseBlocks('```\na').at(-1).text, 'a');
});
