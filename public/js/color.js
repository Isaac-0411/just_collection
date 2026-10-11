// Derives a readable, eye-catching theme from a folder's cover image.
// All images are served same-origin from /uploads, so the canvas is never
// tainted and we can safely read pixel data.

const FALLBACK = {
  accent: "#7f9c87",
  bg1: "#f6f4ee",
  bg2: "#eef1ea",
  surface: "#ffffff",
  text: "#29332e",
  muted: "#6d7a72",
  line: "rgba(41, 51, 46, 0.12)",
};

function rgbToHsl(r, g, b) {
  r /= 255; g /= 255; b /= 255;
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const l = (max + min) / 2;
  let h = 0;
  let s = 0;
  const d = max - min;
  if (d !== 0) {
    s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
    switch (max) {
      case r: h = (g - b) / d + (g < b ? 6 : 0); break;
      case g: h = (b - r) / d + 2; break;
      default: h = (r - g) / d + 4;
    }
    h /= 6;
  }
  return [h, s, l];
}

const hsl = (h, s, l) => `hsl(${Math.round(((h % 1) + 1) % 1 * 360)} ${Math.round(s)}% ${Math.round(l)}%)`;
const hsla = (h, s, l, a) => `hsla(${Math.round(((h % 1) + 1) % 1 * 360)} ${Math.round(s)}% ${Math.round(l)}% / ${a})`;
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

function pickDominant(pixels) {
  const buckets = new Map();
  for (let i = 0; i < pixels.length; i += 4) {
    const a = pixels[i + 3];
    if (a < 125) continue;
    const [h, s, l] = rgbToHsl(pixels[i], pixels[i + 1], pixels[i + 2]);
    if (l < 0.06 || l > 0.96) continue; // ignore near-black / near-white
    if (s < 0.12) continue; // ignore grays — they are not "eye catching"

    // Bucket by hue (18), saturation (3) and lightness (3).
    const hb = Math.floor(h * 18);
    const sb = Math.floor(s * 3);
    const lb = Math.floor(l * 3);
    const key = `${hb}:${sb}:${lb}`;
    const rec = buckets.get(key) || { w: 0, h: 0, s: 0, l: 0, n: 0 };
    // Weight: vivid, mid-lightness colors stand out more than dull ones.
    const weight = (0.4 + s) * (1 - Math.abs(l - 0.5) * 0.9);
    rec.w += weight;
    rec.h += h; rec.s += s; rec.l += l; rec.n += 1;
    buckets.set(key, rec);
  }
  let best = null;
  for (const rec of buckets.values()) {
    if (!best || rec.w > best.w) best = rec;
  }
  if (!best) return null;
  return { h: best.h / best.n, s: best.s / best.n, l: best.l / best.n };
}

export function paletteFromImage(img) {
  try {
    const size = 56;
    const canvas = document.createElement("canvas");
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(img, 0, 0, size, size);
    const { data } = ctx.getImageData(0, 0, size, size);
    const dom = pickDominant(data);
    if (!dom) return { ...FALLBACK };

    const h = dom.h;
    // Accent: keep the image's colour but make sure it is punchy and readable.
    const accentS = clamp(dom.s * 100, 42, 82);
    const accentL = clamp(dom.l * 100, 42, 60);

    return {
      accent: hsl(h, accentS, accentL),
      accentInk: accentL > 62 ? hsl(h, 40, 14) : "#ffffff",
      bg1: hsl(h, clamp(accentS * 0.32, 14, 30), 97),
      bg2: hsl(h, clamp(accentS * 0.4, 18, 36), 92),
      surface: hsl(h, clamp(accentS * 0.18, 6, 16), 99.3),
      text: hsl(h, clamp(accentS * 0.32, 14, 26), 15),
      muted: hsl(h, clamp(accentS * 0.24, 10, 22), 42),
      line: hsla(h, clamp(accentS * 0.3, 14, 30), 30, 0.16),
    };
  } catch {
    return { ...FALLBACK };
  }
}

export function paletteFromHex(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex).trim());
  if (!m) return { ...FALLBACK };
  const n = parseInt(m[1], 16);
  const [h, s, l] = rgbToHsl((n >> 16) & 255, (n >> 8) & 255, n & 255);
  const accentS = clamp(s * 100, 42, 82);
  const accentL = clamp(l * 100, 42, 60);
  return {
    accent: hsl(h, accentS, accentL),
    accentInk: accentL > 62 ? hsl(h, 40, 14) : "#ffffff",
    bg1: hsl(h, clamp(accentS * 0.32, 14, 30), 97),
    bg2: hsl(h, clamp(accentS * 0.4, 18, 36), 92),
    surface: hsl(h, clamp(accentS * 0.18, 6, 16), 99.3),
    text: hsl(h, clamp(accentS * 0.32, 14, 26), 15),
    muted: hsl(h, clamp(accentS * 0.24, 10, 22), 42),
    line: hsla(h, clamp(accentS * 0.3, 14, 30), 30, 0.16),
  };
}

export function applyTheme(palette) {
  const p = palette || FALLBACK;
  const root = document.documentElement.style;
  root.setProperty("--theme-accent", p.accent);
  root.setProperty("--theme-accent-ink", p.accentInk || "#ffffff");
  root.setProperty("--theme-bg1", p.bg1);
  root.setProperty("--theme-bg2", p.bg2);
  root.setProperty("--theme-surface", p.surface);
  root.setProperty("--theme-text", p.text);
  root.setProperty("--theme-muted", p.muted);
  root.setProperty("--theme-line", p.line);
  document.body.classList.add("themed");
}

export function clearTheme() {
  document.body.classList.remove("themed");
}

export function loadImage(src) {
  return new Promise((resolve) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = src;
  });
}
