# Notices

Palverse is licensed under the GNU Affero General Public License v3.0 (see [LICENSE](LICENSE)). This file lists third-party
material included in or used by this repository, and what the licence does not cover.

## Trademarks
"Palverse", the Palverse logo and the brand files in `site/brand/`, `brand-src/`, `site/assets/logos/` and the desktop agent icons
are trademarks of the Palverse project. The AGPL covers the code; it does not grant rights to use these names or logos for your
own product or service. If you run a modified copy publicly, give it your own name and logo.

The icons in `site/assets/` for Chrome, Claude, YouTube and Grok (and `frontend/logo-src/grok.svg`) are trademarks of their
owners (Google, Anthropic, Google, xAI) and are used only to name those services in the app.

## Bundled in the frontend (`site/assets/office.js`)
| Package | Licence |
|---|---|
| three.js 0.170.0 | MIT |

Build and test tools (not shipped): esbuild 0.28.2 (MIT), Playwright 1.64.1 (Apache-2.0).
The login page loads the Firebase JavaScript SDK from Google's CDN (Apache-2.0).

## 3D models and textures
CC0 1.0 (public domain); sources in [site/assets/models/README.md](site/assets/models/README.md):
Quaternius ("Ultimate Modular Men/Women" packs) via Poly Pizza, and Poly Haven textures and HDRI.

## Python packages
Installed from PyPI at build time (not included here); see `api-py/requirements.txt`, `sitebuilder/service/requirements.txt`,
`sitebuilder/gateway/requirements.txt` and each service's own requirements. Their licences apply to them.

## Images to confirm before the first public release
The theme pictures in `site/assets/themes/` and the setup pictures in `site/assets/wizard/` must be the project's own work
(or under a licence that allows redistribution) before the repository is published.
