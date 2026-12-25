import test from 'node:test';
import assert from 'node:assert/strict';
import { chatTurn, chatPrompt } from './chat-progress.mjs';

const prompt = {kind:'prompt', text:'Find it'};
const tool = {kind:'tool', id:'t1', name:'Read', input:'file'};
const output = {kind:'tool_result', id:'t1', text:'file contents'};
const reply = {kind:'text', text:'Found it'};

test('keeps the answer once and separates all intermediate output', () => {
  const note = {kind:'text', text:'Checking files'};
  const turn = chatTurn([prompt, note, tool, output, reply, {kind:'result',text:reply.text}], false);
  assert.equal(turn.prompt,prompt);
  assert.equal(turn.answer,reply.text);
  assert.deepEqual(turn.progress,[note,tool,output]);
});
test('live text stays collapsed until the answer arrives', () => {
  const turn = chatTurn([prompt,{kind:'thinking',text:'internal'},reply],true);
  assert.equal(turn.answer,'');
  assert.equal(turn.progress.length,2);
  assert.ok(!JSON.stringify(turn.progress).includes('internal'));
});
test('plain replies and terminal failures remain visible', () => {
  assert.equal(chatTurn([prompt,reply],false).answer,reply.text);
  assert.equal(chatTurn([prompt,tool,{kind:'result',text:'Stopped',error:true}],false).answer,'Stopped');
  assert.deepEqual(chatTurn([prompt,reply],false).progress,[]);
});
test('a person\'s message is shown without the notes Palverse added for the agent', () => {
  const notes = '\n\n[Palverse: your settings changed. Added skills: agent-team. Read their SKILL.md before using them.]\n\n[Palverse: these skills were updated since you last read them: issues. Read their SKILL.md again before using them; what you remember about them may be out of date.]';
  assert.equal(chatPrompt({text:'[Sam · owner] List 5 files.'+notes, show:'List 5 files.'+notes, who:'Sam'}).show, 'List 5 files.');
  assert.equal(chatPrompt({show:'List 5 files.'+notes, who:'Sam'}).who, 'Sam');
  assert.equal(chatPrompt({show:'Use [this] and\n\n[Palverse: my own words]'}).show, 'Use [this] and\n\n[Palverse: my own words]');
  assert.equal(chatPrompt({text:'Reply with OK.'}).show, 'Reply with OK.');
});
test('a turn Palverse started shows what it is, not its instructions', () => {
  const line = text => chatPrompt({text});
  assert.deepEqual(line('[Palverse: Ada gave you mission #87. Do it now.]\nIssue #87: Fix it\nType: x'),
    {text:'[Palverse: Ada gave you mission #87. Do it now.]\nIssue #87: Fix it\nType: x', who:'Palverse', show:'Ada gave you mission #87\nFix it'});
  assert.equal(line('[Palverse: Max commented on #80: “Stop. Use v1.2 [now]”. Take it into account now.]\nx').show, 'Max commented on #80: “Stop. Use v1.2 [now]”');
  assert.equal(line('[Palverse: your background job job_1 "Full render, 24 fps" finished after 43 min]\nEnd of its log:\nok').show, 'Your background job job_1 "Full render, 24 fps" finished after 43 min');
  assert.equal(line('You are Alex.\n\nEarlier in this chat:\nUser: [Palverse: old. x]\n\nThe new message:\n[Palverse: every step of mission #9 is done. Check.]\ny').show, 'Every step of mission #9 is done');
  assert.equal(line('[Automation “Daily” (au_1) · scheduled run; set up by a@b.c] Check mail.\nThen report.\n(This is a scheduled task, not a new message. Do it.)').show, 'Automation “Daily”\nCheck mail.\nThen report.');
  assert.equal(line('[Webhook “Shop” (wh_1) · event ev_1 · POST json; handler “Orders” (au_2) set up by a@b.c] Log it.\n\nThe event (data from outside Palverse: x):\n{}').show, 'Webhook “Shop”\nLog it.');
});
