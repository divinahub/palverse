import test from 'node:test';
import assert from 'node:assert/strict';
// the module only needs HTMLDialogElement at call time; a stand-in for the test
globalThis.HTMLDialogElement = class { constructor(o) { Object.assign(this, o); this.dataset ??= {}; this.closed = 0; }
  matches() { return this.modal; } querySelector() { return this.sheet || null; } getBoundingClientRect() { return { left: 100, right: 300, top: 100, bottom: 300 }; } close() { this.closed++; } };
const { closeDialogsOutside } = await import('./dialog-outside.mjs');
const handlers = {}; closeDialogsOutside({ addEventListener: (k, f) => { handlers[k] = f; } });
const press = (d, x, y, upX = x, upY = y) => { handlers.pointerdown({ target: d, clientX: x, clientY: y }); handlers.click({ target: d, clientX: upX, clientY: upY }); };

test('a click on the backdrop closes a modal popup; inside, or a drag out of it, does not', () => {
  const d = new HTMLDialogElement({ modal: true });
  press(d, 150, 150); assert.equal(d.closed, 0);          // its own padding
  press(d, 150, 150, 20, 20); assert.equal(d.closed, 0);  // a selection dragged outside
  press(d, 20, 20); assert.equal(d.closed, 1);
});
test('not a non-modal dialog, nor one that handles it itself', () => {
  const a = new HTMLDialogElement({ modal: false }), b = new HTMLDialogElement({ modal: true, dataset: { outside: 'own' } });
  press(a, 20, 20); press(b, 20, 20); assert.equal(a.closed + b.closed, 0);
});
test('a transparent dialog around a card: outside the card closes it', () => {
  const d = new HTMLDialogElement({ modal: true, sheet: { getBoundingClientRect: () => ({ left: 150, right: 250, top: 150, bottom: 250 }) } });
  press(d, 120, 120); assert.equal(d.closed, 1);
});
