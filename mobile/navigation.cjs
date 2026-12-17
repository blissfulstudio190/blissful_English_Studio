'use strict';

// This is a build-time choice, not an editable address field. Never route credentials
// to a guessed hostname or a user-supplied origin.
const PRODUCTION_ORIGIN = 'https://blissful-english.onrender.com';
const APP_USER_AGENT = 'BlissfulStudioApp/1.0';

function studioOrigin(value = PRODUCTION_ORIGIN) {
  const url = new URL(value);
  if (url.protocol !== 'https:' || url.username || url.password ||
      url.pathname !== '/' || url.search || url.hash || url.port) {
    throw new Error('Set BLISSFUL_STUDIO_ORIGIN to an HTTPS origin with no path, port or credentials.');
  }
  return url.origin;
}

function classifyNavigation(raw, origin = PRODUCTION_ORIGIN, { isTopFrame = true } = {}) {
  if (typeof raw !== 'string' || !raw || raw.trim() !== raw || /[\x00-\x20\x7f\\]/.test(raw)) return 'block';
  let url;
  try { url = new URL(raw); } catch { return 'block'; }
  if (url.username || url.password) return 'block';
  if (url.protocol === 'https:') {
    if (url.origin === origin) return 'studio';
    // Allow HTTPS embeds on iOS, but never route a third-party top-level
    // page into the authenticated webview. Android may omit frame metadata.
    return isTopFrame === false ? 'frame' : 'external';
  }
  if (isTopFrame === false) return raw === 'about:blank' ? 'frame' : 'block';
  if (['mailto:', 'tel:', 'webcal:'].includes(url.protocol)) return 'external';
  return 'block';
}

module.exports = { PRODUCTION_ORIGIN, APP_USER_AGENT, studioOrigin, classifyNavigation };
