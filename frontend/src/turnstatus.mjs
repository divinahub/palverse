// The status line under Chat (agentchat.js) and a session in Sessions (remoteagents.js), like a coding agent's footer:
//   – ready │ claude-opus-5-5 │ 14.1k in · 45 out │ [▓░░░░░░░░░] 1% 12.1k/1m │ ✓ 3s
// state ready / thinking; the model; this turn's tokens; the context in use against the model's window; the last turn's result and time.
export const kfmt = n => n == null ? '' : n >= 1e6 ? +(n / 1e6).toFixed(n >= 1e7 ? 0 : 1) + 'm' : n >= 1e3 ? +(n / 1e3).toFixed(n >= 1e4 ? 0 : 1) + 'k' : String(n);
export const cfmt = usd => '$' + (usd >= 1 ? usd.toFixed(2) : usd >= 0.01 ? usd.toFixed(3) : usd > 0 ? usd.toFixed(4) : '0');  // $0.0076, $0.052, $1.25
export const dfmt = ms => ms == null ? '' : ms < 1000 ? ms + 'ms' : ms < 60000 ? Math.round(ms / 1000) + 's' : Math.floor(ms / 60000) + 'm ' + Math.round(ms % 60000 / 1000) + 's';
export function statusParts(m = {}, busy = false, state = true) {  // state false: one turn's line (no ready / thinking)
  const out = !state ? [] : [busy ? { cls: 'busy', text: '● thinking', title: 'The agent is working on your message' } : { cls: 'ok', text: '– ready', title: 'Waiting for your message' }];
  if (m.model) out.push({ text: m.model, title: 'Model' });
  if (m.in != null || m.out != null) out.push({ text: `${kfmt(m.in || 0)} in · ${kfmt(m.out || 0)} out`, title: 'Tokens of the last turn: read (input, cache included) and written' });
  if (m.cost != null) out.push({ text: cfmt(m.cost), title: 'What the last turn cost on your API key (at the provider\'s prices)' });
  if (m.window && m.context != null) {
    const pct = Math.min(100, Math.round(m.context / m.window * 100)), full = Math.round(pct / 10);
    out.push({ cls: pct >= 80 ? 'warn' : '', text: `[${'▓'.repeat(full)}${'░'.repeat(10 - full)}] ${pct}% ${kfmt(m.context)}/${kfmt(m.window)}`,
               title: `Context: ${m.context.toLocaleString('en')} of ${m.window.toLocaleString('en')} tokens in use` });
  } else if (m.context != null) out.push({ text: `context ${kfmt(m.context)}`, title: 'Tokens in the conversation now' });
  if (m.ms == null && m.ok != null && !busy) out.push(m.ok ? { cls: 'ok', text: '✓ done', title: 'The last turn finished successfully' }
    : { cls: 'bad', text: '✗ failed', title: 'The last turn failed' });  // a brain that does not report its time (Codex)
  if (m.ms != null && !busy) out.push(m.ok === false
    ? { cls: 'bad', text: `✗ ${dfmt(m.ms)}`, title: `The last turn failed after ${dfmt(m.ms)}` }
    : { cls: 'ok', text: `✓ ${dfmt(m.ms)}`, title: `The last turn finished successfully and took ${dfmt(m.ms)}` });
  return out;
}
export const statusHTML = (m, busy, esc, state = true) => statusParts(m, busy, state).map(p => `<span${p.cls ? ` class="${p.cls}"` : ''} title="${esc(p.title)}">${esc(p.text)}</span>`).join('<i>│</i>');
