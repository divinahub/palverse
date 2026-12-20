// A model picker grouped by family (Fireworks AI: DeepSeek, Qwen, MiniMax, GLM): each model shows what it is best at and its price
// per 1M tokens, in its option and in the line under the picker (staff_wiring.Fireworks.model_groups). Used by Agent Settings and Onboarding.
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const usd = n => '$' + (Math.round(n * 100) / 100).toFixed(2);

export const priceText = p => p ? `${usd(p.input)} input · ${usd(p.output)} output per 1M tokens` : '';
export const hintText = m => m ? [m.hint, priceText(m.price)].filter(Boolean).join(' — ') : '';
export const findModel = (groups, id) => { for (const g of groups || []) { const m = g.models.find(x => x.id === id); if (m) return m; } return null; };

// <select name="model"> + the hint line for the chosen model; an unknown saved model stays selectable (shown by its id)
export function groupedModelSelect(groups, value, extra = '') {
  const known = findModel(groups, value);
  const opt = m => `<option value="${esc(m.id)}"${m.id === value ? ' selected' : ''} data-hint="${esc(hintText(m))}">${esc(m.label)}${m.price ? ` · ${usd(m.price.input)} / ${usd(m.price.output)}` : ''}</option>`;
  return `<select name="model" data-model-hints${extra}>${known || !value ? '' : `<option value="${esc(value)}" selected data-hint="">${esc(value)}</option>`}${
    (groups || []).map(g => `<optgroup label="${esc(g.family)}">${g.models.map(opt).join('')}</optgroup>`).join('')}</select>
    <small class="muted" data-model-hint style="display:block;margin-top:4px">${esc(hintText(known))}</small>`;
}

// keeps the hint line under every such picker in root in step with its choice (once per root)
export function bindModelHints(root) {
  if (!root || root.__pvModelHints) return; root.__pvModelHints = true;
  root.addEventListener('change', e => {
    const s = e.target; if (!s.matches || !s.matches('select[data-model-hints]')) return;
    const line = s.parentElement && s.parentElement.querySelector('[data-model-hint]');
    if (line) line.textContent = s.selectedOptions[0]?.dataset.hint || '';
  });
}
