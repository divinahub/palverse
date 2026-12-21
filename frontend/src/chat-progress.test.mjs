import test from 'node:test';
import assert from 'node:assert/strict';
import { chatTurn } from './chat-progress.mjs';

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
