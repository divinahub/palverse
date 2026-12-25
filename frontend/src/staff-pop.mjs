// Staff popup (click a character): title dot, "Doing", "Recent task" and "Open issues" rows. Pure helpers, tested in staff-pop.test.mjs.
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const hhmm = ts => { if (!ts) return ''; const d = new Date(ts); return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); };

// green = working or ready, yellow = in between, red = needs attention
export const DOT = { green: '#2ecc71', yellow: '#f1c40f', red: '#e74c3c' };
export const dotOf = st => ['busy', 'idle', 'online'].includes(st) ? 'green' : ['alert', 'offline', 'inactive'].includes(st) ? 'red' : 'yellow';

// The issue a task is about: task ids like "issue-42", "issue_42", "issue#42" or "#42", when that issue exists.
export function taskIssue(task, issues) {
  const m = /(?:^|[^a-z])issue[-_#]?(\d{1,7})$/i.exec(String(task?.task_id || '')) || /^#(\d{1,7})$/.exec(String(task?.task_id || ''));
  const id = m && +m[1];
  return id && (issues || []).some(x => x.id == id) ? id : null;
}
const taskLink = (task, issues, label) => { const id = taskIssue(task, issues); return id ? `<a href="#" data-oi="${id}">${label}</a>` : label; };

// What the staff is doing now, said like a person would.
// Not connected: a call to action. Owners/admins (who can open Agent Settings) get the link; members are told who can do it.
export function setupHTML(b, name, canSetup) {
  const who = esc(name || b.name || 'this staff');
  return canSetup ? `Not working yet — <a href="#" class="cta" data-swopen="${esc(b.id)}">Set up ${who} in Agent Settings →</a>`
    : `Not working yet — ask your workspace owner to set up ${who}`;
}
export function doingHTML(b, issues, { name, canSetup } = {}) {
  if (b.status == 'inactive') return setupHTML(b, name, canSetup);
  const st = b.status, task = b.work?.task, what = task ? esc(task.text || 'a task') : '';
  if (st == 'busy') return task ? `Working on ${taskLink(task, issues, what)}${task.started ? ` <small>since ${hhmm(task.started)}</small>` : ''}` : 'Busy working…';
  if (st == 'queued') return task ? `About to start ${taskLink(task, issues, what)}` : 'Getting ready…';
  if (st == 'waiting') return task ? `Waiting on ${taskLink(task, issues, what)}` : 'Waiting for a reply…';
  if (st == 'alert') return task ? `Stuck on ${taskLink(task, issues, what)}` : 'Stuck — something failed';
  if (st == 'idle') return 'Chilling… ☕';
  if (st == 'offline') return 'Away right now';
  return b.work?.last_update ? `Quiet since ${hhmm(b.work.last_update)}` : 'No word yet';
}

// The last finished task, else the last thing the staff said, else nothing yet.
export function recentHTML(b, issues) {
  const r = b.recent;
  if (r && (r.text || r.task_id)) {
    const what = taskLink(r, issues, esc(r.text || r.task_id));
    return `${r.state == 'failed' ? 'Couldn’t finish' : 'Finished'} ${what}${r.updated ? ` <small>at ${hhmm(r.updated)}</small>` : ''}`;
  }
  if (b.last && b.last.text) return `Said “${esc(b.last.text)}” <small>at ${hhmm(b.last.ts)}</small>`;
  return 'Nothing yet';
}

export const openIssuesHTML = (b, n) => n ? `<a href="#" data-ia="${esc(b.id)}">${n} open ${n == 1 ? 'mission' : 'missions'} →</a>` : 'None';

export const OPEN_STATUSES = ['proposed', 'approved', 'open', 'done'];
// The category shown on a mission.
export const missionCategory = () => 'Task';
export const isOpenIssue = x => OPEN_STATUSES.includes(x.status);
