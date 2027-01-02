// A separate opt-in view, deliberately not attached to the live garden until
// reviewed, versioned master artwork has passed the release gate.
// The caller owns growth, watering, collection state, privacy and the pot.
export function watercolorFramePath(version, species, point, width, {current = true} = {}) {
  if (!/^[a-z0-9][a-z0-9-]{0,39}$/.test(String(version))) throw new TypeError('invalid art version');
  if (!Number.isInteger(species) || species < 0 || species >= 30) throw new RangeError('invalid species');
  if (!Number.isInteger(point) || point < 0 || point > 99) throw new RangeError('invalid growth point');
  if (current && point >= 90) return null; // existing seed-burial renderer
  const size = width <= 512 ? 512 : 1024;
  return '/static/garden/watercolor/' + version + '/species-' + String(species).padStart(2, '0') +
    '/' + String(point).padStart(3, '0') + '-' + size + '.webp';
}

export function createWatercolorFrameView(host, {version, createImage = () => new Image(),
  reduceMotion = () => globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false} = {}) {
  let request = 0, disposed = false, currentImage = null, motion = null;
  const images = new Map();
  function load(url) {
    if (images.has(url)) return images.get(url);
    const image = createImage();
    image.alt = '';
    image.decoding = 'async';
    image.src = url;
    const ready = image.decode().then(() => image, error => { images.delete(url); throw error; });
    // Only current and imminent frames are retained; never load all 3000 images.
    images.set(url, ready);
    while (images.size > 3) images.delete(images.keys().next().value);
    return ready;
  }
  function cancelMotion() { motion?.cancel(); motion = null; }
  async function show(species, point, width, options) {
    if (disposed) return false;
    const rev = ++request;
    const url = watercolorFramePath(version, species, point, width, options);
    if (url === null) {
      cancelMotion(); host.replaceChildren(); currentImage = null;
      return false; // caller uses the existing seed-burial view
    }
    let image;
    try { image = await load(url); } catch { return false; }
    if (disposed || rev !== request) return false;
    // Exactly one complete painted frame is visible. Do not crossfade, stretch
    // an axis, or stack transient clones. A failed decode keeps the old frame.
    cancelMotion();
    Object.assign(image.style, {display: 'block', width: '100%', height: '100%', objectFit: 'contain',
      transformOrigin: '50% 74.65%', pointerEvents: 'none'});
    host.replaceChildren(image);
    currentImage = image;
    return true;
  }
  function prefetch(species, point, width, options) {
    if (disposed) return;
    const url = watercolorFramePath(version, species, point, width, options);
    if (url) void load(url).catch(() => {});
  }
  function sway() {
    if (!currentImage || reduceMotion() || typeof currentImage.animate !== 'function') return;
    cancelMotion();
    motion = currentImage.animate([{transform: 'rotate(0deg)'}, {transform: 'rotate(-0.7deg)'},
      {transform: 'rotate(0.7deg)'}, {transform: 'rotate(0deg)'}],
      {duration: 1800, easing: 'ease-in-out', iterations: 1});
  }
  function dispose() { disposed = true; request++; cancelMotion(); images.clear(); host.replaceChildren(); currentImage = null; }
  return Object.freeze({show, prefetch, sway, dispose});
}
