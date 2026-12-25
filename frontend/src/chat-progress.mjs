// One session turn. The host usually repeats the final text in its result event.
export function chatTurn(events, running) {
  const prompt = events.find(e => e.kind === 'prompt');
  let result, lastText;
  for (const event of events) {
    if (event.kind === 'result') result = event;
    if (event.kind === 'text') lastText = event;
  }
  const answer = result?.text || (!running && !result?.error ? lastText?.text : '') || '';
  const progress = [];
  for (const e of events) {
    if (e.kind === 'prompt' || e.kind === 'result') continue;
    if (e === lastText && answer && e.text?.trim() === answer.trim()) continue;
    // Deliberation is represented by a status, never the underlying reasoning.
    progress.push(e.kind === 'thinking' ? {kind: 'text', text: 'Planning the next step'} : e);
  }
  return {prompt, result, answer, progress};
}

// Notes Palverse adds to a person's message for the agent (staff_wiring.py settings_note, skill versions, GitHub links; app.py's attached images).
const ADDED = /\s*\n\n\[(?:Palverse: (?:your settings changed\. |these skills were updated since |this message has a GitHub link\. )|Attached image\(s\), saved in your workspace: )[\s\S]*\]\s*$/;
const withoutNotes = t => t.replace(/^\[Palverse: [\s\S]*?\]\n\n/, '').replace(ADDED, '').trim();
// The first sentence of a note, leaving quoted text whole.
const SENTENCE = /^(?:“[^”]*”|"[^"]*"|\.(?![\s\]]|$)|\](?!\n|$)|[^“".\]])+/;

// What Chat shows of a turn's prompt: the person's own words. A turn Palverse started (a mission, an approval, an automation, a job)
// shows one line saying what it is, not the instructions the agent got. Sessions keeps the whole prompt.
export function chatPrompt(e) {
  if (e.show) return {...e, show: withoutNotes(e.show) || e.show};
  const full = String(e.text || ''), mark = '\nThe new message:\n', at = full.lastIndexOf(mark);
  const text = at < 0 ? full : full.slice(at + mark.length);  // a new session starts with an introduction and the earlier chat
  const auto = /(?:^|\n)\[(Automation|Webhook) “([^”\n]*)”[^\n]*?set up by [^\]\n]*\] ([\s\S]*?)(?=\n\(This is a scheduled task|\n\nThe event \(data from outside|$)/.exec(text);
  if (auto) return {...e, who: 'Palverse', show: `${auto[1]} “${auto[2]}”\n${auto[3].replace(ADDED, '').trim()}`};
  const note = /(?:^|\n)\[Palverse: /.exec(text);
  const line = note && SENTENCE.exec(text.slice(note.index + note[0].length))?.[0].trim();
  if (line) {
    const title = /\nIssue #\d+: (.*)/.exec(text)?.[1] || '';  // the mission it is about (agent_issues.py brief_text)
    return {...e, who: 'Palverse', show: line[0].toUpperCase() + line.slice(1) + (title && '\n' + title)};
  }
  return {...e, show: withoutNotes(text) || text};
}
