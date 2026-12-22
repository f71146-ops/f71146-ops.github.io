// Membangun / memperbarui mirror-queue.json dari katalog modelsByBrand di index.html.
// PENTING:
// - Tidak pernah menulis URL firmwarefile.com atau sumber tebakan apa pun.
// - "candidates" hanya diisi manusia (lewat PR/edit manual) dengan URL mirror kandidat
//   (Google Drive / Mega / MediaFire / server resmi vendor). Script ini hanya
//   menyinkronkan daftar model, dan SELALU menjaga (preserve) candidates yang sudah ada.
import { readFileSync, writeFileSync, existsSync } from 'node:fs';

const html = readFileSync('index.html', 'utf8');
const start = html.indexOf('const modelsByBrand=') + 'const modelsByBrand='.length;
const end = html.indexOf('const olderModels=', start);
if (start < 20 || end < 0) throw new Error('modelsByBrand not found');
const source = html.slice(start, end).trim().replace(/;$/, '');
const catalog = Function(`return (${source})`)();

// Muat queue lama (jika ada) supaya candidates hasil kurasi manual tidak hilang.
let previousItems = new Map();
let previousRevalidateOffset = 0;
if (existsSync('mirror-queue.json')) {
  try {
    const prev = JSON.parse(readFileSync('mirror-queue.json', 'utf8'));
    for (const item of prev.items || []) {
      if (item && item.key) previousItems.set(item.key, item);
    }
    if (typeof prev.revalidate_offset === 'number') previousRevalidateOffset = prev.revalidate_offset;
  } catch (err) {
    console.warn('mirror-queue.json lama tidak terbaca, membuat ulang dari nol:', err.message);
  }
}

const items = [];
const seen = new Set();
for (const [brand, models] of Object.entries(catalog)) {
  for (const model of models) {
    const key = `${brand} ${model}`;
    if (seen.has(key)) continue;
    seen.add(key);
    const prevItem = previousItems.get(key);
    // Kandidat yang sudah dikurasi manual sebelumnya tetap dipakai.
    // "page" (sisa skema lama berbasis firmwarefile.com) sengaja TIDAK dibawa.
    const candidates = Array.isArray(prevItem?.candidates) ? prevItem.candidates : [];
    items.push({ key, brand, model, candidates });
  }
}

// offset dijaga tetap valid terhadap panjang daftar baru.
let offset = 0;
if (existsSync('mirror-queue.json')) {
  try {
    const prev = JSON.parse(readFileSync('mirror-queue.json', 'utf8'));
    if (typeof prev.offset === 'number' && prev.offset < items.length) offset = prev.offset;
  } catch {
    // diabaikan, offset tetap 0
  }
}
const revalidate_offset = previousRevalidateOffset < items.length ? previousRevalidateOffset : 0;

writeFileSync(
  'mirror-queue.json',
  JSON.stringify({ offset, revalidate_offset, items }, null, 2) + '\n'
);
console.log(`Queue disinkronkan: ${items.length} model (offset=${offset}, revalidate_offset=${revalidate_offset}).`);
