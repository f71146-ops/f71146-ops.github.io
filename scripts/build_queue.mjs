import { readFileSync, writeFileSync } from 'node:fs';

const html = readFileSync('index.html', 'utf8');
const start = html.indexOf('const modelsByBrand=') + 'const modelsByBrand='.length;
const end = html.indexOf('const olderModels=', start);
if (start < 20 || end < 0) throw new Error('modelsByBrand not found');
const source = html.slice(start, end).trim().replace(/;$/, '');
const catalog = Function(`return (${source})`)();
const slug = value => value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const urls = [];
const seen = new Set();
for (const [brand, models] of Object.entries(catalog)) {
  if (!['Samsung', 'Xiaomi', 'Redmi', 'POCO', 'OPPO', 'realme', 'vivo', 'Infinix', 'TECNO'].includes(brand)) continue;
  for (const model of models) {
    const key = `${brand} ${model}`;
    if (seen.has(key)) continue;
    seen.add(key);
    const page = brand === 'Samsung' ? `https://firmwarefile.com/samsung-${slug(model)}/` : `https://firmwarefile.com/${slug(model)}/`;
    urls.push({ key, brand, model, page });
  }
}
writeFileSync('mirror-queue.json', JSON.stringify({ offset: 0, items: urls }, null, 2) + '\n');
console.log(`Queued ${urls.length} models`);
