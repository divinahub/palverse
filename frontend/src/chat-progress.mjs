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
