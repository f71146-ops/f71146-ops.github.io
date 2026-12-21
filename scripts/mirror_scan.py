import json, re, time, urllib.request
from pathlib import Path

QUEUE = Path('mirror-queue.json')
OUT = Path('firmware-data.json')
BATCH_SIZE = 25

def to_direct(url):
    # Google Drive Direct Link
    gd_match = re.search(r'drive\.google\.com/(?:file/d/|open\?id=|uc\?id=)([a-zA-Z0-9_-]+)', url)
    if gd_match:
        return f'https://drive.google.com/uc?export=download&id={gd_match.group(1)}'
    
    # MediaFire Direct (basic attempt)
    if 'mediafire.com/file/' in url:
        return url # MediaFire usually needs browser/scraping for direct, keep as is for now
        
    return url

def fetch(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.read().decode('utf-8', 'ignore')
    except:
        return ""

def find_mirrors(html):
    # Cari Google Drive, Mega, MediaFire
    patterns = [
        r'https?://drive\.google\.com/[^\s"\'<>]+',
        r'https?://mega\.nz/[^\s"\'<>]+',
        r'https?://www\.mediafire\.com/file/[^\s"\'<>]+'
    ]
    links = []
    for p in patterns:
        links.extend(re.findall(p, html))
    return list(dict.fromkeys(links))

if not QUEUE.exists():
    print("Queue empty.")
    exit()

queue = json.loads(QUEUE.read_text(encoding='utf-8'))
data = json.loads(OUT.read_text(encoding='utf-8')) if OUT.exists() else {}

start = queue.get('offset', 0)
items = queue['items'][start:start + BATCH_SIZE]

print(f"Scanning batch {start} to {start + len(items)}...")

for item in items:
    key = item['key']
    # Gunakan sumber internal scanner, tapi JANGAN simpan URL sumber ke data final
    source_page = item.get('page', '')
    if not source_page: continue
    
    html = fetch(source_page)
    mirrors = find_mirrors(html)
    
    if mirrors:
        # Ambil mirror pertama, ubah ke direct jika Google Drive
        direct = to_direct(mirrors[0])
        data[key] = {
            "mirror": direct,
            "status": "verified"
        }
        print(f"[OK] {key}")
    else:
        print(f"[NO] {key}")
    
    time.sleep(1)

# Update offset
new_offset = start + BATCH_SIZE
if new_offset >= len(queue['items']):
    new_offset = 0

queue['offset'] = new_offset
QUEUE.write_text(json.dumps(queue, indent=2), encoding='utf-8')
OUT.write_text(json.dumps(data, indent=2), encoding='utf-8')
