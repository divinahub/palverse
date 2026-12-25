// Every modal popup (<dialog> opened with showModal) closes on a click outside it, on its backdrop.
// Not a text selection dragged out of it: the press and the click both have to land outside.
// A dialog that handles this itself (it must not close while sending) carries data-outside="own".
// A click on the backdrop targets the dialog itself; so does one on its own padding, hence the box check.
// #missionWin is transparent around its card (.sheet): outside the card counts as outside.
const outside = (d, e) => {
  if (!(d instanceof HTMLDialogElement) || e.target !== d || !d.matches('[open]:modal') || d.dataset.outside === 'own') return false;
  const r = (d.querySelector(':scope > .sheet') || d).getBoundingClientRect();
  return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
};
let down = null;
export function closeDialogsOutside(root = document) {
  root.addEventListener('pointerdown', e => { down = outside(e.target, e) ? e.target : null; }, true);
  root.addEventListener('click', e => { const d = down; down = null; if (d && outside(d, e)) d.close(); }, true);
}
