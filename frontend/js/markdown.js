/**
 * The little Markdown that models write, as a tree of plain objects. It never produces HTML:
 * an answer can repeat text from a malicious document.
 */

const BULLET = /^\s*[-*•]\s+(.*)$/;
const NUMBERED = /^\s*\d{1,3}[.)]\s+(.*)$/;
const HEADING = /^#{1,6}\s+(.*)$/;
const INLINE = /\*\*(.+?)\*\*|`([^`]+)`|\[(\d{1,2})\]/g;

export function parseBlocks(text) {
  const blocks = [];
  let open = null;
  const add = (type, item) => {
    if (open?.type !== type) blocks.push((open = { type, items: [] }));
    open.items.push(item);
  };
  const lines = text.split('\n');
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (line.trimStart().startsWith('```')) {
      const code = [];
      for (i += 1; i < lines.length && !lines[i].trimStart().startsWith('```'); i += 1) {
        code.push(lines[i]);
      }
      blocks.push({ type: 'code', text: code.join('\n') });
      open = null;
      continue;
    }
    const bullet = BULLET.exec(line);
    const numbered = NUMBERED.exec(line);
    const heading = HEADING.exec(line);
    if (!line.trim()) open = open?.type === 'paragraph' ? null : open;
    else if (bullet) add('bullets', parseInline(bullet[1]));
    else if (numbered) add('numbers', parseInline(numbered[1]));
    else if (heading) {
      blocks.push({ type: 'paragraph', items: [[{ type: 'strong', text: heading[1] }]] });
      open = null;
    } else add('paragraph', parseInline(line));
  }
  return blocks;
}

export function parseInline(text) {
  const parts = [];
  let position = 0;
  for (const match of text.matchAll(INLINE)) {
    if (match.index > position) parts.push({ type: 'text', text: text.slice(position, match.index) });
    if (match[1]) parts.push({ type: 'strong', text: match[1] });
    else if (match[2]) parts.push({ type: 'code', text: match[2] });
    else parts.push({ type: 'cite', number: Number(match[3]) });
    position = match.index + match[0].length;
  }
  if (position < text.length) parts.push({ type: 'text', text: text.slice(position) });
  return parts;
}
