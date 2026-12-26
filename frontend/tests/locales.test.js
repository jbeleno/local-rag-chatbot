import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';

import en from '../js/locales/en.js';
import es from '../js/locales/es.js';

const root = new URL('..', import.meta.url);
const read = (path) => readFileSync(new URL(path, root), 'utf8');
const placeholders = (text) => [...text.matchAll(/\{\w+\}/g)].map(([name]) => name).sort();

test('both languages have the same texts with the same gaps', () => {
  assert.deepEqual(Object.keys(en).sort(), Object.keys(es).sort());
  for (const key of Object.keys(es)) assert.deepEqual(placeholders(en[key]), placeholders(es[key]), key);
});

test('every text that the page asks for exists, and none is left over', () => {
  const modules = readdirSync(new URL('js/', root)).filter((name) => name.endsWith('.js'));
  const code = modules.map((name) => read(`js/${name}`)).join('\n');
  const html = read('index.html');
  const asked = [...html.matchAll(/data-i18n(?:-label)?="(\w+)"/g)].map(([, key]) => key);
  const called = [...code.matchAll(/\bt\('(\w+)'/g)].map(([, key]) => key);
  assert.deepEqual([...asked, ...called].filter((key) => !(key in es)), []);

  const isUsed = (key) =>
    key.startsWith('error_') || html.includes(`"${key}"`) || code.includes(`'${key}'`);
  assert.deepEqual(Object.keys(es).filter((key) => !isUsed(key)), []);
});
