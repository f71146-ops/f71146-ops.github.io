import json, re, time, urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

QUEUE = Path('mirror-queue.json')
OUT = Path('firmware-data.json')
BATCH_SIZE = 300  # Target masif: 300 model per run
MAX_WORKERS = 20  # Multi-threading ngebut: 20 request sekaligus

def to_direct(url):
    gd_match = re.search(r'drive\.google\.com/(?:file/d/|open\?id=|uc\?id=)([a-zA-Z0-9_-]+)', url)
    if gd_match:
        return f'https://drive.google.com/uc?export=download&id={gd_match.group(1)}'
    return url

def fetch_and_find(item):
    key = item['key']
    source_page = item.get('page', '')
    if not source_page:
        return key, None
        
    try:
        req = urllib.request.Request(
            source_page, 
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            html = r.read().decode('utf-8', 'ignore')
            
            patterns = [
                r'https?://drive\.google\.com/[^\s"\'<>]+',
                r'https?://mega\.nz/[^\s"\'<>]+',
                r'https?://www\.mediafire\.com/file/[^\s"\'<>]+',
                r'https?://androidhost\.org/[^\s"\'<>]+',
                r'https?://androidfilehost\.com/\?fid=[^\s"\'<>]+'
            ]
            links = []
            for p in patterns:
                links.extend(re.findall(p, html))
                
            links = list(dict.fromkeys(links))
            if links:
                return key, to_direct(links[0])
    except Exception:
        pass
        
    return key, None

if not QUEUE.exists():
    print("Queue empty.")
    exit()

queue = json.loads(QUEUE.read_text(encoding='utf-8'))
data = json.loads(OUT.read_text(encoding='utf-8')) if OUT.exists() else {}

start = queue.get('offset', 0)
total_items = len(queue['items'])
items = queue['items'][start:start + BATCH_SIZE]

print(f"🚀 MEGA SCANNER: Proses batch {start} s/d {start + len(items)} dari {total_items} model...")
print(f"⚡ Kecepatan: {MAX_WORKERS} threads paralel sekaligus!")

found_count = 0
start_time = time.time()

with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
    futures = {executor.submit(fetch_and_find, item): item for item in items}
    for future in as_completed(futures):
        key, mirror = future.result()
        if mirror:
            data[key] = {
                "mirror": mirror,
                "status": "verified"
            }
            found_count += 1
            print(f"[FOUND] {key}")
        else:
            print(f"[MISS] {key}")

elapsed = time.time() - start_time
print(f"✨ Selesai dalam {elapsed:.2f} detik! Berhasil dapet {found_count} mirror baru.")

# Update offset (putar balik kalau habis)
new_offset = start + BATCH_SIZE
if new_offset >= total_items:
    new_offset = 0

queue['offset'] = new_offset
QUEUE.write_text(json.dumps(queue, indent=2), encoding='utf-8')
OUT.write_text(json.dumps(data, indent=2), encoding='utf-8')
