"""
Scanner mirror multi-sumber untuk FlashBase.

ATURAN KERAS (jangan dilanggar):
- TIDAK PERNAH mengambil/mengenali firmwarefile.com sebagai sumber.
- TIDAK PERNAH menebak atau membuat URL firmware sendiri.
- Hanya memvalidasi URL kandidat yang sudah ada di mirror-queue.json
  (field "candidates", diisi manusia lewat edit/PR) atau URL yang sudah
  tersimpan sebelumnya di firmware-data.json (untuk pengecekan link mati).
- Hanya menyimpan URL ke firmware-data.json jika benar-benar lolos validasi
  jaringan (request berhasil + bukan halaman kategori/pencarian + host diizinkan).
- Tidak pernah menandai status "verified" tanpa validasi nyata.

Cara kerja tiap run (dipakai oleh GitHub Actions, bisa dilanjutkan dari offset):
1. Ambil BATCH_SIZE item berikutnya dari mirror-queue.json (lanjut dari offset).
   Untuk tiap item, validasi urutan candidates-nya; kandidat pertama yang valid
   dipakai dan disimpan ke firmware-data.json.
2. Revalidasi ulang REVALIDATE_BATCH entri yang SUDAH ada di firmware-data.json
   (lanjut dari revalidate_offset) untuk mendeteksi link mati -> dihapus otomatis
   kalau sudah tidak valid, sehingga tampil "Belum tersedia" di katalog.
3. Simpan offset baru supaya run berikutnya (dijadwalkan harian / manual) lanjut,
   bukan mengulang dari awal.
"""
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

QUEUE = Path('mirror-queue.json')
OUT = Path('firmware-data.json')

BATCH_SIZE = 25           # item queue baru yang dicek per run
REVALIDATE_BATCH = 25      # entri firmware-data.json lama yang dicek ulang per run
REQUEST_TIMEOUT = 20
SLEEP_BETWEEN_REQUESTS = 1.5

USER_AGENT = 'Mozilla/5.0 (compatible; FlashBaseMirrorBot/1.0; +https://flashbase.my.id/)'

BLOCKED_HOSTS = {'firmwarefile.com', 'www.firmwarefile.com'}

# Host yang dianggap "mirror langsung" sah sesuai aturan pemilik situs.
SHARE_HOSTS = {
    'drive.google.com': 'gdrive',
    'docs.google.com': 'gdrive',
    'mega.nz': 'mega',
    'mega.io': 'mega',
    'mediafire.com': 'mediafire',
    'www.mediafire.com': 'mediafire',
    'download.mediafire.com': 'mediafire',
}

# Domain resmi vendor yang boleh dipakai sebagai mirror "server resmi vendor".
# Hanya domain, TIDAK PERNAH path/URL firmware spesifik yang ditebak.
OFFICIAL_VENDOR_HOSTS = {
    'developers.google.com': 'vendor',
    'dl.google.com': 'vendor',
    'ota.googleapis.com': 'vendor',
    'android.googleapis.com': 'vendor',
    'updates.cdn-apple.com': 'vendor',
    'secure-appldnld.apple.com': 'vendor',
    'bigota.d.miui.com': 'vendor',
    'cdnrom.miui.com': 'vendor',
    'otafsg2.h2os.com': 'vendor',
    'otafsg1.h2os.com': 'vendor',
}

CATEGORY_OR_SEARCH_MARKERS = (
    '/search', '?s=', '?q=', '/category/', '/categories/', '/tag/', '/tags/',
    '/page/', '/wp-admin', 'site:search',
)

FIRMWARE_EXTENSIONS = (
    '.zip', '.rar', '.7z', '.tar', '.tar.gz', '.tgz', '.md5', '.img', '.bin',
    '.ozip', '.ofp', '.pac', '.ipsw', '.nb0', '.kdz', '.dz', '.ipa',
)


def classify_host(hostname):
    if not hostname:
        return None
    hostname = hostname.lower()
    if hostname in BLOCKED_HOSTS or hostname.endswith('.firmwarefile.com'):
        return None
    for host, kind in SHARE_HOSTS.items():
        if hostname == host or hostname.endswith('.' + host):
            return kind
    for host, kind in OFFICIAL_VENDOR_HOSTS.items():
        if hostname == host or hostname.endswith('.' + host):
            return kind
    return None


def looks_like_category_or_search(url_lower):
    return any(marker in url_lower for marker in CATEGORY_OR_SEARCH_MARKERS)


def http_check(url):
    """Lakukan request nyata. Return (status_code, headers, final_url) atau raise."""
    req = urllib.request.Request(url, method='HEAD', headers={'User-Agent': USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            return resp.status, resp.headers, resp.geturl()
    except urllib.error.HTTPError as exc:
        if exc.code == 405:
            # Sebagian server menolak HEAD; coba GET dengan Range kecil.
            req2 = urllib.request.Request(
                url, method='GET',
                headers={'User-Agent': USER_AGENT, 'Range': 'bytes=0-0'}
            )
            with urllib.request.urlopen(req2, timeout=REQUEST_TIMEOUT) as resp:
                return resp.status, resp.headers, resp.geturl()
        raise


def validate(url):
    """Validasi satu URL kandidat. Return dict {'ok':bool,'reason':str,'host':str|None}."""
    if not url or not url.strip():
        return {'ok': False, 'reason': 'empty_url', 'host': None}
    url = url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        return {'ok': False, 'reason': 'invalid_url', 'host': None}
    hostname = (parsed.hostname or '').lower()
    if hostname in BLOCKED_HOSTS or hostname.endswith('.firmwarefile.com'):
        return {'ok': False, 'reason': 'blocked_host_firmwarefile', 'host': hostname}
    if looks_like_category_or_search(url.lower()):
        return {'ok': False, 'reason': 'looks_like_category_or_search_page', 'host': hostname}
    kind = classify_host(hostname)
    if kind is None:
        return {'ok': False, 'reason': 'host_not_allowlisted', 'host': hostname}
    try:
        status, headers, final_url = http_check(url)
    except Exception as exc:  # noqa: BLE001 - kita harus catat semua jenis kegagalan jaringan
        return {'ok': False, 'reason': f'request_failed:{exc}', 'host': hostname}
    if status not in (200, 201, 206):
        return {'ok': False, 'reason': f'bad_status:{status}', 'host': hostname}
    final_lower = (final_url or url).lower()
    if looks_like_category_or_search(final_lower):
        return {'ok': False, 'reason': 'redirected_to_category_or_search_page', 'host': hostname}
    if kind in ('gdrive', 'mega', 'mediafire'):
        # Jenis mirror ini memang berupa halaman share, diizinkan eksplisit oleh aturan.
        return {'ok': True, 'reason': 'share_host_ok', 'host': kind}
    # kind == 'vendor': wajib terbukti direct-download.
    content_disposition = headers.get('Content-Disposition', '') if headers else ''
    content_type = (headers.get('Content-Type', '') if headers else '').lower()
    is_binary_type = any(
        token in content_type
        for token in ('application/octet-stream', 'application/zip', 'application/x-', 'application/gzip')
    )
    has_firmware_extension = final_lower.endswith(FIRMWARE_EXTENSIONS)
    if content_disposition or is_binary_type or has_firmware_extension:
        return {'ok': True, 'reason': 'vendor_direct_download_detected', 'host': kind}
    return {'ok': False, 'reason': 'vendor_not_direct_download', 'host': kind}


def load_json(path, default):
    if not path.exists():
        return default
    text = path.read_text(encoding='utf-8-sig')  # tangani BOM kalau ada
    if not text.strip():
        return default
    return json.loads(text)


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def now_iso():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def main():
    queue = load_json(QUEUE, {'offset': 0, 'revalidate_offset': 0, 'items': []})
    data = load_json(OUT, {})

    items = queue.get('items', [])
    offset = queue.get('offset', 0) or 0
    revalidate_offset = queue.get('revalidate_offset', 0) or 0

    # --- 1) Proses batch kandidat baru dari queue ---
    batch = items[offset:offset + BATCH_SIZE]
    checked_any = False
    for item in batch:
        key = item.get('key')
        candidates = item.get('candidates') or []
        if not candidates:
            continue
        found = None
        for candidate_url in candidates:
            checked_any = True
            result = validate(candidate_url)
            time.sleep(SLEEP_BETWEEN_REQUESTS)
            if result['ok']:
                found = (candidate_url, result)
                break
            print(f"tolak kandidat [{key}] {candidate_url}: {result['reason']}")
        if found:
            url, result = found
            data[key] = {
                'brand': item.get('brand'),
                'model': item.get('model'),
                'url': url,
                'host': result['host'],
                'status': 'verified',
                'verified_at': now_iso(),
            }
            print(f"mirror tervalidasi: {key} ({result['host']})")
        else:
            print(f"tidak ada kandidat valid: {key}")

    new_offset = 0 if offset + BATCH_SIZE >= len(items) else offset + BATCH_SIZE

    # --- 2) Revalidasi entri lama di firmware-data.json (deteksi link mati) ---
    existing_keys = list(data.keys())
    if existing_keys:
        start = revalidate_offset % len(existing_keys)
        revalidate_keys = (existing_keys * 2)[start:start + REVALIDATE_BATCH]
        seen_this_round = set()
        for key in revalidate_keys:
            if key in seen_this_round:
                continue
            seen_this_round.add(key)
            entry = data.get(key)
            if not entry or not entry.get('url'):
                continue
            checked_any = True
            result = validate(entry['url'])
            time.sleep(SLEEP_BETWEEN_REQUESTS)
            if result['ok']:
                entry['status'] = 'verified'
                entry['verified_at'] = now_iso()
                print(f"revalidasi ok: {key}")
            else:
                print(f"link mati, dihapus: {key} ({result['reason']})")
                del data[key]
        new_revalidate_offset = (start + REVALIDATE_BATCH) % max(len(existing_keys), 1)
    else:
        new_revalidate_offset = 0

    if not checked_any:
        print('Tidak ada kandidat atau entri untuk divalidasi pada batch ini (semua kosong).')

    queue['offset'] = new_offset
    queue['revalidate_offset'] = new_revalidate_offset
    save_json(QUEUE, queue)
    save_json(OUT, data)
    print(f"Selesai. offset={new_offset} revalidate_offset={new_revalidate_offset} total_mirror={len(data)}")


if __name__ == '__main__':
    main()
