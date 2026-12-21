import json, re, time, urllib.request
from pathlib import Path

QUEUE = Path('mirror-queue.json')
OUT = Path('firmware-data.json')
BATCH_SIZE = 20

def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; FlashBaseBot/1.0; +https://flashbase.my.id/)'} )
    with urllib.request.urlopen(req, timeout=20) as response:
        return response.read().decode('utf-8', 'ignore')

def mirrors(page):
    pattern = r'https?://(?:drive\.google\.com|mega\.nz|www\.mediafire\.com)[^"\'<>\s]+'
    return list(dict.fromkeys(re.findall(pattern, page)))

queue = json.loads(QUEUE.read_text(encoding='utf-8'))
data = json.loads(OUT.read_text(encoding='utf-8')) if OUT.exists() else {}
start = queue['offset']
items = queue['items'][start:start + BATCH_SIZE]
for item in items:
    try:
        found = mirrors(fetch(item['page']))
        if found:
            data[item['key']] = {'brand': item['brand'], 'model': item['model'], 'page': item['page'], 'mirror': found[0], 'status': 'candidate'}
            print(f"mirror: {item['key']}")
        else:
            print(f"none: {item['key']}")
    except Exception as exc:
        print(f"error: {item['key']}: {exc}")
    time.sleep(2)
queue['offset'] = 0 if start + BATCH_SIZE >= len(queue['items']) else start + BATCH_SIZE
QUEUE.write_text(json.dumps(queue, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
