// Temporary availability switch shared by the menu and Marketplace.
export const FACEBOOK_POST_WRITER_ENABLED = false;

// Which WORK menu tiles are shown. A tile follows its hired staff, except Vault:
// product info Iris reads is edited there, so Vault is available when Website Builder or Customer Insights is hired.
export function workVisible(hired, key) {
  if (key === 'fbpost' && !FACEBOOK_POST_WRITER_ENABLED) return false;
  const h = hired || {};
  if (key === 'vault') return !!(h.sitebuilder || h.insights);
  return !!h[key];
}
