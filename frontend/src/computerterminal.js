export const terminalCss = `
#swp dialog.pool-dialog.terminal{width:min(960px,96vw);height:min(610px,85dvh);max-width:96vw;padding:0;border:1px solid #444;border-radius:16px;background:#1e1e1e;color:#d6d6d6;overflow:hidden;box-shadow:0 20px 80px #0008;color-scheme:dark}
#swp .terminal[open]{display:flex;flex-direction:column}
#swp .terminal header,#swp .terminal footer{display:flex;align-items:center;gap:10px;padding:0 16px;flex:none;font:13px system-ui}
#swp .terminal header{height:48px;border-bottom:1px solid #333}
#swp .terminal header strong{line-height:46px;border-bottom:2px solid #ddd;font-weight:500;letter-spacing:.06em}
#swp .terminal header span{margin-left:auto;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#swp .terminal button,#swp .terminal select{color:#ddd;background:transparent;border:1px solid transparent;padding:4px 7px;font:13px system-ui;min-height:30px;width:auto;margin:0;border-radius:5px}
#swp .terminal button:hover,#swp .terminal select{background:#333}
#swp .terminal header button{padding:4px;display:grid;place-items:center;min-width:30px}
#swp .terminal button:focus-visible{outline:2px solid #76adff}
#swp .terminal form{display:flex;flex-direction:column;flex:1;min-height:0;margin:0}
#swp .terminal .screen{flex:1;min-height:0;overflow:auto;padding:16px 20px 28px 32px;scrollbar-color:#555 #252525;font:15px/1.52 ui-monospace,SFMono-Regular,Consolas,monospace;overflow-wrap:anywhere;user-select:text;cursor:text}
#swp .terminal .path{color:#66aaff;font-weight:600}
#swp .terminal .cmd{position:relative;display:flex;gap:10px;white-space:pre-wrap}
#swp .terminal .cmd:before{content:'❯';color:#63d49c;font-weight:bold}
#swp .terminal .cmd:after{content:'';position:absolute;left:-19px;top:.53em;width:8px;height:8px;border-radius:50%;background:#4387ae}
#swp .terminal .cmd.live:after{background:none;border:1px solid #888}
#swp .terminal textarea[name=compCmd]{background:transparent;border:0;box-shadow:none;outline:none;color:#f1f1f1;caret-color:#82efb3;font:inherit;padding:0;margin:0;min-height:1.52em;max-height:35dvh;field-sizing:content;resize:none;flex:1;min-width:0}
#swp .terminal .output{white-space:pre-wrap;color:#ccc}
#swp .terminal .fail{color:#ff8585}
#swp .terminal .info{color:#aaa;font-size:13px;margin-bottom:14px}
#swp .terminal .time{color:#f6db70}
#swp .terminal footer{border-top:1px solid #383838;padding-block:10px;color:#bbb}
#swp .terminal footer button{margin-left:auto}
#swp .terminal footer .run{margin-left:0;background:#95e5b6;color:#10291b;font-weight:600;padding-inline:16px}
@media(max-width:580px){#swp .terminal .hint{display:none}#swp .terminal header,#swp .terminal footer{padding-inline:10px;gap:4px}#swp .terminal .screen{font-size:16px;padding-right:12px}#swp .terminal header strong{font-size:11px}}
`;

export function terminal(t, c, shell, esc) {
  const history = t.history || [], last = history.at(-1), disabled = t.closed || t.running || !c.online || c.paused;
  const path = cwd => `<div class="path">${esc(cwd || (c.user ? c.user + '@' : '') + c.name)}</div>`;
  const command = cmd => `<div class="cmd"><span>${esc(cmd)}</span></div>`;
  const lines = history.map(h => {
    const r = h.result, failure = h.error || (r?.closed && r.exit == null && !r.timeout ? 'Session ended' : r?.timeout ? 'Timed out' : r?.exit !== 0 ? 'Exit ' + r?.exit : '');
    return path(h.cwd) + command(h.command) +
      (r?.stdout ? `<div class="output">${esc(r.stdout.replace(/\r?\n$/, ''))}</div>` : '') +
      (r?.stderr ? `<div class="output fail">${esc(r.stderr.replace(/\r?\n$/, ''))}</div>` : '') +
      `<div class="info"><span class="${failure ? 'fail' : ''}">${esc(failure || 'Exit 0')}</span> · <span class="time">${h.ms < 1000 ? h.ms + 'ms' : (h.ms / 1000).toFixed(1) + 's'}</span></div>`;
  }).join('');
  const out = [last?.result?.stdout, last?.result?.stderr].filter(Boolean).join('\n');
  return `<dialog class="pool-dialog conn-dialog terminal" aria-label="Command line">
    <header><strong>TERMINAL</strong><span>${esc(shell)} – ${esc(c.name)}</span>
      <button type="button" data-term-clear title="Clear history" aria-label="Clear history" ${t.running ? 'disabled' : ''}><svg width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7" fill="none"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 9v9m4-9v9"/></svg></button>
      <button data-computer-dismiss data-comp-tool-close aria-label="Close terminal" title="Close terminal"><svg width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path d="M5 5l14 14M19 5 5 19"/></svg></button></header>
    <form data-comp-cli-form="${esc(c.id)}">
      <div class="screen"><div class="info">${t.terminal ? (t.closed ? 'Session ended. Reopen the terminal to start a new shell.' : 'Session · Shell state is kept until you close this terminal or leave it idle for 10 minutes.') : 'This terminal remembers your directory. Other shell settings reset after each command.'}${c.mode !== 'auto' ? ' Approve each command on the computer.' : ''}</div>
        ${lines}${path(t.cwd)}
        ${t.running ? command(t.command) + '<div role="status" class="time">' + (t.status === 'queued' ? 'Waiting for the computer…' : 'Running…') + '</div>' :
        `<div class="cmd live"><textarea name="compCmd" rows="1" aria-label="Command" placeholder="Enter a command" spellcheck="false" autocapitalize="off" autocomplete="off" autocorrect="off" ${disabled ? 'disabled' : ''}>${esc(t.draft)}</textarea></div>`}
      </div>
      <footer><span class="hint">↑ ↓ History · Shift+Enter New line</span>
        <select name="compTimeout" aria-label="Stop after" title="Stop after" ${t.running ? 'disabled' : ''}>${[[30,'30 s'],[120,'2 min'],[300,'5 min']].map(([v,l]) => `<option value="${v}" ${t.timeout === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
        <button type="button" data-hook-copy="${esc(out)}" ${out ? '' : 'disabled'}>Copy output</button>
        <button class="run" ${disabled ? 'disabled' : ''}>Run ↵</button></footer>
    </form></dialog>`;
}

export function commandKey(e, t) {
  const a = e.target;
  if (e.isComposing || !t || t.running || a.disabled) return;
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    if (!e.repeat) a.form.requestSubmit();
    return;
  }
  if (!['ArrowUp','ArrowDown'].includes(e.key) || e.shiftKey || e.ctrlKey || e.metaKey || e.altKey || a.selectionStart !== a.selectionEnd) return;
  const up = e.key === 'ArrowUp', history = t.history || [];
  if (!history.length || (up ? a.value.slice(0, a.selectionStart) : a.value.slice(a.selectionEnd)).includes('\n')) return;
  e.preventDefault();
  const i = t.index ?? history.length;
  if (i === history.length) t.saved = a.value;
  t.index = Math.max(0, Math.min(history.length, i + (up ? -1 : 1)));
  a.value = t.draft = history[t.index]?.command ?? t.saved;
  a.setSelectionRange(a.value.length, a.value.length);
}
