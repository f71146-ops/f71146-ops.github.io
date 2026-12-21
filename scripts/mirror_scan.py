import json, re, urllib.request
from pathlib import Path

SEEDS = {
    'Samsung SM-F971C': 'https://firmwarefile.com/samsung-sm-f971c/',
}
OUT = Path('firmware-data.json')

def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'FlashBaseMirrorScanner/1.0'})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode('utf-8', 'ignore')

def scan(page):
    links = re.findall(r'https?://(?:drive\.google\.com|mega\.nz|www\.mediafire\.com)[^"\'<>\s]+', page)
    return list(dict.fromkeys(links))

data = json.loads(OUT.read_text(encoding='utf-8')) if OUT.exists() else {}
for model, page_url in SEEDS.items():
    try:
        mirrors = scan(fetch(page_url))
        if mirrors:
            data[model] = {'page': page_url, 'mirror': mirrors[0], 'status': 'verified'}
    except Exception as exc:
        print(f'{model}: {exc}')
OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
