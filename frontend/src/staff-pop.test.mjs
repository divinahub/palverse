import test from 'node:test';
import assert from 'node:assert/strict';
import { dotOf, taskIssue, doingHTML, recentHTML, openIssuesHTML, isOpenIssue, missionCategory } from './staff-pop.mjs';

const issues = [{ id: 42, status: 'open' }, { id: 7, status: 'closed' }];

test('status dot: green working/ready, red needs attention, yellow in between', () => {
  assert.deepEqual(['busy', 'idle', 'alert', 'offline', 'inactive', 'queued', 'waiting', 'unknown'].map(dotOf),
    ['green', 'green', 'red', 'red', 'red', 'yellow', 'yellow', 'yellow']);
});

test('a task links to its issue only when that issue exists', () => {
  assert.equal(taskIssue({ task_id: 'issue-42' }, issues), 42);
  assert.equal(taskIssue({ task_id: '#42' }, issues), 42);
  assert.equal(taskIssue({ task_id: 'issue-99' }, issues), null);
  assert.equal(taskIssue({ task_id: 'review-42' }, issues), null);
});

test('doing reads naturally', () => {
  assert.equal(doingHTML({ status: 'idle' }, issues), 'Chilling… ☕');
  const busy = doingHTML({ status: 'busy', work: { task: { task_id: 'issue-42', text: 'Fix <menu>' } } }, issues);
  assert.match(busy, /^Working on <a href="#" data-oi="42">Fix &lt;menu&gt;<\/a>/);
  const cta = doingHTML({ id: 'alex-t1', status: 'inactive' }, issues, { name: 'Alex', canSetup: true });
  assert.equal(cta, 'Not working yet — <a href="#" class="cta" data-swopen="alex-t1">Set up Alex in Agent Settings →</a>');
  assert.equal(doingHTML({ id: 'alex-t1', status: 'inactive' }, issues, { name: 'Alex' }), 'Not working yet — ask your workspace owner to set up Alex');
});

test('recent task: last finished task, else last message, else nothing', () => {
  assert.match(recentHTML({ recent: { task_id: 'issue-42', text: 'Menu', state: 'done', updated: 1 } }, issues), /^Finished <a href="#" data-oi="42">Menu<\/a>/);
  assert.match(recentHTML({ recent: { text: 'Deploy', state: 'failed' } }, issues), /^Couldn’t finish Deploy/);
  assert.match(recentHTML({ last: { text: 'hi', ts: 1 } }, issues), /^Said “hi”/);
  assert.equal(recentHTML({}, issues), 'Nothing yet');
});


test('open issues link filters by assignee', () => {
  assert.equal(openIssuesHTML({ id: 'alex-t1' }, 0), 'None');
  assert.equal(openIssuesHTML({ id: 'alex-t1' }, 3), '<a href="#" data-ia="alex-t1">3 open missions →</a>');
  assert.equal(isOpenIssue({ status: 'done' }) && !isOpenIssue({ status: 'closed' }), true);
});
