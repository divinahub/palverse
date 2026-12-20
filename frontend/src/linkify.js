// v129: detect http(s) links in plain message text. Pure (no DOM) so it can be unit-tested.
// Returns segments [{t:'text'|'url', v, href}]. Callers must render via textContent / DOM, never innerHTML.
const TLD = 'com|net|org|io|vn|co|ai|app|dev|me|info|biz|edu|gov|xyz|link|ly|gl|be|tv|to|sh|so|gg|uk|us|cn|jp|kr|sg|asia|online|site|store|tech';
const RE = new RegExp(String.raw`\bhttps?:\/\/[^\s<>"'\u3000-\u303f\uff00-\uffef\u4e00-\u9fff]+|(?<![@\w.\/-])(?:www\.)?(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:${TLD})(?![a-z0-9-])(?:\/[^\s<>"'\u3000-\u303f\uff00-\uffef\u4e00-\u9fff]*)?`, 'gi');
const TRAIL = /[.,;:!?…'"”’)\]}>]+$/;
function trim(u) {
  let m;
  while ((m = u.match(TRAIL))) {
    const ch = u[u.length - 1];
    // keep a closing paren if it balances one inside the URL (e.g. wikipedia links)
    if (ch == ')' && (u.split('(').length > u.split(')').length - 1)) break;
    u = u.slice(0, -1);
  }
  return u;
}
export function linkify(s) {
  s = String(s ?? ''); const out = []; let last = 0; RE.lastIndex = 0; let m;
  while ((m = RE.exec(s))) {
    const raw = trim(m[0]); if (!raw) continue;
    const bare = !/^https?:\/\//i.test(raw);
    if (bare && !/^www\./i.test(raw) && !raw.includes('/')) { continue; } // bare domains only with www. or a path
    let href = bare ? 'https://' + raw : raw;
    try { const u = new URL(href); if (u.protocol != 'http:' && u.protocol != 'https:') continue; href = u.href; } catch { continue; }
    if (m.index > last) out.push({ t: 'text', v: s.slice(last, m.index) });
    out.push({ t: 'url', v: raw, href }); last = m.index + raw.length; RE.lastIndex = last;
  }
  if (last < s.length) out.push({ t: 'text', v: s.slice(last) });
  return out;
}
// Replace text nodes inside el with text + <a> nodes. Safe: only textContent/href set.
export function linkifyEl(el) {
  const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), nodes = [];
  while (w.nextNode()) if (!w.currentNode.parentElement.closest('a')) nodes.push(w.currentNode);
  for (const n of nodes) {
    const seg = linkify(n.nodeValue); if (!seg.some(x => x.t == 'url')) continue;
    const f = document.createDocumentFragment();
    for (const x of seg) {
      if (x.t == 'text') { f.appendChild(document.createTextNode(x.v)); continue; }
      const a = document.createElement('a'); a.href = x.href; a.textContent = x.v; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.className = 'pvl';
      a.addEventListener('click', e => e.stopPropagation()); f.appendChild(a);
    }
    n.replaceWith(f);
  }
}
