'use strict';

// This is a build-time choice, not an editable address field. Never route credentials
// to a guessed hostname or a user-supplied origin.
const PRODUCTION_ORIGIN = 'https://blissful-english.onrender.com';
const APP_USER_AGENT = 'BlissfulStudioApp/1.0';

// Use the same strict parsing rules for build configuration and WebView navigation.
function parseNavigationUrl(raw) {
  if (typeof raw !== 'string' || !raw || raw.trim() !== raw || /[\x00-\x20\x7f\\]/.test(raw)) return null;
  try {
    const url = new URL(raw);
    return url.username || url.password ? null : url;
  } catch {
    return null;
  }
}

function studioOrigin(value = PRODUCTION_ORIGIN) {
  const url = parseNavigationUrl(value);
  if (!url || url.protocol !== 'https:' ||
      url.pathname !== '/' || url.search || url.hash || url.port) {
    throw new Error('Set BLISSFUL_STUDIO_ORIGIN to an HTTPS origin with no path, port or credentials.');
  }
  return url.origin;
}

function classifyNavigation(raw, origin = PRODUCTION_ORIGIN, { isTopFrame = true } = {}) {
  const url = parseNavigationUrl(raw);
  if (!url) return 'block';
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
