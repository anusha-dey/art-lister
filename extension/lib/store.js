// Her art folder, through Chrome's folder access (File System Access API).
//
//   <her folder>/art-data.json          all artwork details + where each piece is listed
//   <her folder>/art-data.json.bak      previous version
//   <her folder>/Photos/A0001/01.jpg    upload-ready copy (upright, max 3000px, no camera data/GPS)
//   <her folder>/Photos/A0001/thumbs/01.jpg
//
// Chrome only keeps a *reference* to the folder (in IndexedDB) plus its permission.
// Same layout as the old Python app, so an existing folder is picked up as-is.
import { nextId, normalize, nowIso } from "./model.js";

const DB = "art-lister", STORE = "kv", DATA = "art-data.json", PHOTOS = "Photos";
const MAX_EDGE = 3000, THUMB_EDGE = 400;
const PHOTO_NAME = /^\d{2,}\.jpg$/;
export const FOLDER_NAME = "Art Lister";

export class StoreError extends Error {
  constructor(code, message) { super(message); this.code = code; }
}

// ---------- tiny IndexedDB key/value (folder handles can't go in chrome.storage) ----------
function idb() {
  return new Promise((resolve, reject) => {
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => r.result.createObjectStore(STORE);
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
  });
}
async function kv(mode, fn) {
  const db = await idb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, mode);
    const req = fn(tx.objectStore(STORE));
    tx.oncomplete = () => resolve(req && req.result);
    tx.onerror = () => reject(tx.error);
  });
}
const kvGet = (k) => kv("readonly", (s) => s.get(k));
const kvSet = (k, v) => kv("readwrite", (s) => s.put(v, k));

// ---------- settings (small, in chrome.storage) ----------
// The hidden offscreen page can't use chrome.storage, so the background passes these values in.
let passedIn = null;
export function useValues(values) { passedIn = values; }
async function local(key) {
  if (passedIn) return passedIn[key];
  return (await chrome.storage.local.get(key))[key];
}
export const getSettings = async () => ({ artistName: "", units: "in", ...((await local("settings")) || {}) });
export const saveSettings = async (s) => chrome.storage.local.set({ settings: { ...(await getSettings()), ...s } });

// ---------- the folder ----------
async function testRoot() {
  // Automated tests use the browser's private storage instead of a real folder (no picker, no prompts).
  if (!(await local("useOPFS"))) return null;
  return (await navigator.storage.getDirectory()).getDirectoryHandle(FOLDER_NAME, { create: true });
}

/** Folder status without asking anything: "ready", "permission" (Chrome needs her OK again) or "setup". */
export async function folderStatus() {
  if (await testRoot()) return "ready";
  const h = await kvGet("root");
  if (!h) return "setup";
  return (await h.queryPermission({ mode: "readwrite" })) === "granted" ? "ready" : "permission";
}

export async function folderLabel() {
  if (await testRoot()) return "Test folder";
  return (await kvGet("rootLabel")) || ((await kvGet("root")) || {}).name || "";
}

/** Get the folder. With interactive=true (after a click) Chrome may show its "Allow" prompt. */
export async function getRoot({ interactive = false } = {}) {
  const t = await testRoot();
  if (t) return t;
  const h = await kvGet("root");
  if (!h) throw new StoreError("setup", "Choose your art folder in Art Lister first.");
  let perm = await h.queryPermission({ mode: "readwrite" });
  if (perm !== "granted" && interactive) perm = await h.requestPermission({ mode: "readwrite" });
  if (perm !== "granted") throw new StoreError("permission", "Chrome needs your OK to use your art folder.");
  return h;
}

async function hasData(dir) {
  try { await dir.getFileHandle(DATA); return true; } catch { return false; }
}

/**
 * Let her pick a folder (must be called from a click). If she picks e.g. her OneDrive folder,
 * an "Art Lister" folder is made inside it; if she picks a folder that already has art, it's used as-is.
 */
export async function chooseFolder() {
  const picked = await window.showDirectoryPicker({ id: "art-lister", mode: "readwrite", startIn: "documents" });
  let root = picked, label = picked.name;
  if (picked.name !== FOLDER_NAME && !(await hasData(picked))) {
    root = await picked.getDirectoryHandle(FOLDER_NAME, { create: true });
    label = `${picked.name} › ${FOLDER_NAME}`;
  }
  await root.getDirectoryHandle(PHOTOS, { create: true });
  return { root, label, existing: await hasData(root) };
}

export async function useFolder({ root, label }) {
  await kvSet("root", root);
  await kvSet("rootLabel", label);
}

// ---------- file helpers ----------
async function readText(dir, name) {
  try { return await (await (await dir.getFileHandle(name)).getFile()).text(); } catch { return null; }
}
async function writeFile(dir, name, data) {
  const w = await (await dir.getFileHandle(name, { create: true })).createWritable();
  await w.write(data);
  await w.close(); // Chrome writes to a temporary file and swaps it in on close
}
async function photoDir(root, id, create = false) {
  if (!/^A\d{4,}$/.test(id)) throw new StoreError("bad", "Bad artwork ID");
  const photos = await root.getDirectoryHandle(PHOTOS, { create: true });
  return photos.getDirectoryHandle(id, { create });
}

// ---------- artworks ----------
export async function readAll(root) {
  const text = await readText(root, DATA);
  if (!text) return [];
  const data = JSON.parse(text);
  return (Array.isArray(data) ? data : data.artworks || []).map(normalize);
}

async function writeAll(root, rows) {
  const old = await readText(root, DATA);
  if (old) await writeFile(root, DATA + ".bak", old);
  await writeFile(root, DATA, JSON.stringify({ version: 1, artworks: rows }, null, 2));
}

export async function list(root) { return readAll(root); }
export async function get(root, id) { return (await readAll(root)).find((a) => a.id === id) || null; }

export async function create(root, art) {
  const rows = await readAll(root);
  art = normalize(art);
  art.id = nextId(rows.map((r) => r.id));
  art.created_at = art.updated_at = nowIso();
  rows.push(art);
  await writeAll(root, rows);
  return art;
}

export async function update(root, art) {
  const rows = await readAll(root);
  const i = rows.findIndex((r) => r.id === art.id);
  if (i < 0) throw new StoreError("missing", "I couldn't find that artwork.");
  art = normalize(art);
  art.updated_at = nowIso();
  rows[i] = art;
  await writeAll(root, rows);
  return art;
}

// ---------- photos ----------
export async function listPhotos(root, id) {
  let dir;
  try { dir = await photoDir(root, id); } catch { return []; }
  const names = [];
  for await (const [name, h] of dir.entries()) if (h.kind === "file" && PHOTO_NAME.test(name)) names.push(name);
  return names.sort();
}

async function encode(bitmap, edge, quality) {
  const scale = Math.min(1, edge / Math.max(bitmap.width, bitmap.height));
  const w = Math.round(bitmap.width * scale), h = Math.round(bitmap.height * scale);
  const canvas = new OffscreenCanvas(w, h);
  const ctx = canvas.getContext("2d");
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(bitmap, 0, 0, w, h);
  return canvas.convertToBlob({ type: "image/jpeg", quality }); // re-encoding drops camera data + GPS
}

/** Save one photo she picked as an upload-ready JPEG + thumbnail. Her original file is untouched. */
export async function savePhoto(root, id, file) {
  if (/\.(heic|heif)$/i.test(file.name) || /heic|heif/i.test(file.type)) {
    throw new StoreError("heic", `“${file.name}” is an iPhone HEIC photo, which Chrome can't open. Save it as JPEG first (in the Photos app: Export / Save as JPEG).`);
  }
  let bitmap;
  try { bitmap = await createImageBitmap(file, { imageOrientation: "from-image" }); }
  catch { throw new StoreError("photo", `Couldn't read “${file.name}” as a photo. JPG, PNG or WEBP work best.`); }
  const dir = await photoDir(root, id, true);
  const thumbs = await dir.getDirectoryHandle("thumbs", { create: true });
  const existing = await listPhotos(root, id);
  const n = existing.length ? Math.max(...existing.map((x) => parseInt(x, 10))) + 1 : 1;
  const name = String(n).padStart(2, "0") + ".jpg";
  await writeFile(dir, name, await encode(bitmap, MAX_EDGE, 0.9));
  await writeFile(thumbs, name, await encode(bitmap, THUMB_EDGE, 0.82));
  bitmap.close && bitmap.close();
  return name;
}

export async function readPhoto(root, id, name, { thumb = false } = {}) {
  if (!PHOTO_NAME.test(name)) throw new StoreError("bad", "Bad photo name");
  const dir = await photoDir(root, id);
  try {
    if (thumb) return await (await (await dir.getDirectoryHandle("thumbs")).getFileHandle(name)).getFile();
  } catch { /* fall back to the full photo */ }
  return (await dir.getFileHandle(name)).getFile();
}

async function renumber(root, id, ordered) {
  const dir = await photoDir(root, id);
  let thumbs = null;
  try { thumbs = await dir.getDirectoryHandle("thumbs"); } catch { /* none */ }
  for (const folder of [dir, thumbs].filter(Boolean)) {
    const blobs = [];
    for (const name of ordered) {
      try { blobs.push(await (await folder.getFileHandle(name)).getFile()); } catch { blobs.push(null); }
    }
    for (const name of ordered) { try { await folder.removeEntry(name); } catch { /* gone */ } }
    for (let i = 0; i < blobs.length; i++) if (blobs[i]) await writeFile(folder, String(i + 1).padStart(2, "0") + ".jpg", blobs[i]);
  }
}

export async function makePrimary(root, id, name) {
  const names = await listPhotos(root, id);
  if (!names.includes(name)) throw new StoreError("bad", "Photo not found");
  await renumber(root, id, [name, ...names.filter((n) => n !== name)]);
}

export async function deletePhoto(root, id, name) {
  const dir = await photoDir(root, id);
  await dir.removeEntry(name);
  try { await (await dir.getDirectoryHandle("thumbs")).removeEntry(name); } catch { /* no thumb */ }
  await renumber(root, id, await listPhotos(root, id));
}

// ---------- moving to another folder ----------
async function copyDir(from, to) {
  for await (const [name, h] of from.entries()) {
    if (h.kind === "file") await writeFile(to, name, await h.getFile());
    else await copyDir(h, await to.getDirectoryHandle(name, { create: true }));
  }
}

export async function copyEverything(fromRoot, toRoot) {
  if (await hasData(toRoot)) throw new StoreError("exists", "That folder already has Art Lister art in it. Choose an empty folder.");
  await copyDir(fromRoot, toRoot);
}
