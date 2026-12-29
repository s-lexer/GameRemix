# One zip per asset set for manual download (program: Tools, "Install from archive"). Entry names = the flat names of the GitHub release assets.
# Files come from the local download cache when the hash matches, otherwise from gameremix.pro.   python tools/make_offline_packs.py
import os, glob, hashlib, zipfile, urllib.request, html
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OUT = os.path.join(ROOT, 'dist', 'offline'); os.makedirs(OUT, exist_ok=True)
CACHE = os.path.join(os.environ['LOCALAPPDATA'], 'GameRemix', 'cache', 'assets', 'divine-divinity')
sha = lambda b: hashlib.sha256(b).hexdigest()
rows = []
for mf in sorted(glob.glob(os.path.join(ROOT, 'games', 'divine-divinity', 'manifests', '*.txt'))):
    sid = os.path.basename(mf)[:-4]
    text = open(mf, encoding='utf-8-sig').read().splitlines()
    kv = dict(l.split('=', 1) for l in text if '=' in l and not l.startswith(('file=', '#')))
    local = {os.path.basename(p)[:12]: p for p in glob.glob(os.path.join(CACHE, sid + '-' + kv['version'], '*'))}
    name = '%s-%s.zip' % (sid, kv['version']); zp = os.path.join(OUT, name)
    with zipfile.ZipFile(zp + '.tmp', 'w', zipfile.ZIP_STORED) as z:   # the files are gzip already
        for l in text:
            if not l.startswith('file='): continue
            f = l[5:].split('|'); url, size, want = f[1], int(f[3]), f[4]
            b = open(local[want[:12]], 'rb').read() if want[:12] in local else None
            if b is None or sha(b) != want:
                b = urllib.request.urlopen('https://gameremix.pro/assets/divine-divinity/%s/%s' % (sid, url), timeout=120).read()
            assert len(b) == size and sha(b) == want, (sid, url)
            z.writestr(url.replace('/', '__'), b)
    os.replace(zp + '.tmp', zp)
    rows.append((name, kv['name.ru'], kv['name.en'], os.path.getsize(zp)))
    print(name, os.path.getsize(zp), flush=True)
page = ['<!doctype html><meta charset="utf-8"><title>GameRemix: архивы наборов / set archives</title><body style="font:16px system-ui;max-width:640px;margin:40px auto">',
        '<h1>Архивы наборов / Set archives</h1><p>Скачайте zip, затем в GameRemix: «Инструменты» → «Установить из архива». Нужна версия 1.0.40.<br>Download a zip, then in GameRemix: Tools → Install from archive. Needs 1.0.40.</p><ul>']
page += ['<li><a href="%s">%s / %s</a> — %d МБ</li>' % (n, html.escape(ru), html.escape(en), max(1, round(s / 1048576))) for n, ru, en, s in rows]
open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write('\n'.join(page + ['</ul>']))
print('total', sum(r[3] for r in rows))
