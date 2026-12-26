import { el } from './dom.js';
import { parseBlocks } from './markdown.js';

/** Build the nodes of an answer. `renderCite(number)` returns the button of a `[n]` mark. */
export function renderMarkdown(text, renderCite) {
  const inline = (parts) =>
    parts.map((part) => {
      if (part.type === 'cite') return renderCite(part.number) ?? `[${part.number}]`;
      if (part.type === 'text') return part.text;
      return el(part.type, {}, part.text);
    });
  return parseBlocks(text).map((block) => {
    if (block.type === 'code') return el('pre', {}, el('code', {}, block.text));
    if (block.type === 'paragraph') {
      const lines = block.items.flatMap((item, i) => (i ? [el('br'), ...inline(item)] : inline(item)));
      return el('p', {}, lines);
    }
    const items = block.items.map((item) => el('li', {}, inline(item)));
    return el(block.type === 'bullets' ? 'ul' : 'ol', {}, items);
  });
}
