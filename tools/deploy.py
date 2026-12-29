# Release: build -> tests -> EV sign (SIGN_API) -> verify -> upload to gameremix.pro. latest.txt goes last: it is what switches the players over.
#   python tools/deploy.py [--no-upload] [--force] [--mirror-only]
# SIGN_API / SIGN_TOKEN are read at run time from K-AutoAdmin/scripts/.env.deploy (nothing is copied here). The server is reached through WireGuard.
import os, re, sys, glob, hashlib, subprocess, urllib.request, uuid
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
ENV_FILE = os.environ.get('SIGN_ENV', r'D:\ARM\K-AutoAdmin\scripts\.env.deploy')
OLD_EXE = os.path.join(ROOT, 'games', 'divine-divinity', 'payload', 'patch', 'div_1061.exe')   # 1.0.0.61 (game code, never committed), for the patch tests
SSH = ['-i', os.path.expanduser('~/.ssh/gameremix_ubuntu')]
HOST, DIR, URL = 'root@10.0.40.100', '/var/www/gameremix/dl', 'https://gameremix.pro/dl/'

def run(*a, **kw):
    r = subprocess.run(a, cwd=ROOT, **kw)
    if r.returncode: sys.exit('FAILED (%s): %s' % (r.returncode, ' '.join(map(str, a[:3]))))
    return r
def ssh(cmd): return run('ssh', *SSH, '-p', '8122', HOST, cmd, capture_output=True, text=True).stdout
def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()

def sign(path):
    env = dict(re.findall(r'(?m)^\s*(SIGN_API|SIGN_TOKEN)\s*=\s*["\']?([^"\'\r\n]*?)["\']?\s*$', open(ENV_FILE, encoding='utf-8-sig').read()))
    data, b = open(path, 'rb').read(), uuid.uuid4().hex
    body = ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\nContent-Type: application/octet-stream\r\n\r\n' % (b, os.path.basename(path))).encode() + data + ('\r\n--%s--\r\n' % b).encode()
    req = urllib.request.Request(env['SIGN_API'].rstrip('/') + '/sign', body, {'Authorization': 'Bearer ' + env['SIGN_TOKEN'], 'Content-Type': 'multipart/form-data; boundary=' + b})
    for attempt in range(1, 6):   # the upload over WireGuard resets now and then
        try:
            signed = urllib.request.urlopen(req, timeout=180).read()
            assert len(signed) > len(data), 'the signed file is not larger than the original'
            open(path, 'wb').write(signed); return
        except Exception as e:
            print('sign attempt %d failed: %s' % (attempt, e))
    sys.exit('signing failed')

def signtool():
    return sorted(glob.glob(r'C:\Program Files (x86)\Windows Kits\10\bin\*\x64\signtool.exe'))[-1]

def mirror(ver, exe):   # gameremix.speectra.com (HESTIA): the reserve the updater asks when the main site is down
    name, h, tmp = 'GameRemix-%s.exe' % ver, sha(exe), '/tmp/gr-deploy'
    url = 'https://gameremix.speectra.com/dl/'
    out = os.path.join(ROOT, 'dist', 'deploy', 'mirror'); os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'SHA256.txt'), 'w', newline='\n').write('%s  %s\n' % (h, name))
    open(os.path.join(out, 'latest.txt'), 'w', newline='\n').write('%s|%s%s|%s\n' % (ver, url, name, h))
    run('ssh', 'hestia', 'mkdir -p ' + tmp)
    for src, dst in [(exe, name), (exe, 'GameRemix.exe'), ('src/changelog.ru.txt', 'changelog.ru.txt'), ('src/changelog.en.txt', 'changelog.en.txt'),
                     ('dist/deploy/mirror/SHA256.txt', 'SHA256.txt'), ('dist/deploy/mirror/latest.txt', 'latest.txt')]:
        run('scp', '-q', os.path.relpath(os.path.join(ROOT, src), ROOT), 'hestia:%s/%s' % (tmp, dst))
        run('ssh', 'hestia', 'sudo -n install -o admin -g admin -m 644 %s/%s /home/admin/web/gameremix.speectra.com/public_html/dl/%s' % (tmp, dst, dst))
    live = urllib.request.urlopen(url + 'latest.txt', timeout=60).read().decode().strip()
    got = hashlib.sha256(urllib.request.urlopen(url + name, timeout=300).read()).hexdigest()
    if live.split('|')[0] != ver or got != h: sys.exit('the mirror does not serve what was uploaded: %s %s' % (live, got))
    print('MIRRORED', live)

def main():
    ver = re.search(r'Version = "([0-9.]+)"', open(os.path.join(ROOT, 'src', 'Main.cs'), encoding='utf-8').read()).group(1)
    upload = '--no-upload' not in sys.argv
    if upload and '--mirror-only' not in sys.argv and '--force' not in sys.argv and ssh('ls %s/GameRemix-%s.exe 2>/dev/null || true' % (DIR, ver)).strip():
        sys.exit('%s is already on the server: raise App.Version (or --force)' % ver)
    exe = os.path.join(ROOT, 'dist', 'build', 'GameRemix.exe')
    if '--mirror-only' in sys.argv:   # the already signed and released exe
        run(signtool(), 'verify', '/pa', '/q', exe); return mirror(ver, exe)
    run(sys.executable, 'src/build.py', '--from-release', env=dict(os.environ, OGF_OUT=exe, CHANGELOG_STRICT='1'))
    run(sys.executable, 'tools/test_delivery.py', OLD_EXE, exe)
    sign(exe)
    run(signtool(), 'verify', '/pa', '/q', exe)
    print('signed', exe, os.path.getsize(exe), sha(exe))
    if not upload: return
    name, h = 'GameRemix-%s.exe' % ver, sha(exe)
    out = os.path.join(ROOT, 'dist', 'deploy'); os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'SHA256.txt'), 'w', newline='\n').write('%s  %s\n' % (h, name))
    open(os.path.join(out, 'latest.txt'), 'w', newline='\n').write('%s|%s%s|%s\n' % (ver, URL, name, h))
    for src, dst in [(exe, name), (exe, 'GameRemix.exe'), ('src/changelog.ru.txt', 'changelog.ru.txt'), ('src/changelog.en.txt', 'changelog.en.txt'),
                     ('dist/deploy/SHA256.txt', 'SHA256.txt'), ('dist/deploy/latest.txt', 'latest.txt')]:
        run('scp', *SSH, '-P', '8122', '-q', os.path.relpath(os.path.join(ROOT, src), ROOT), '%s:%s/%s.tmp' % (HOST, DIR, dst))
        ssh('cd %s && chown www-data:www-data %s.tmp && chmod 644 %s.tmp && mv %s.tmp %s' % (DIR, dst, dst, dst, dst))
    live = urllib.request.urlopen(URL + 'latest.txt', timeout=60).read().decode().strip()
    got = hashlib.sha256(urllib.request.urlopen(URL + name, timeout=300).read()).hexdigest()
    if live.split('|')[0] != ver or got != h: sys.exit('the site does not serve what was uploaded: %s %s' % (live, got))
    print('RELEASED', live)
    mirror(ver, exe)

if __name__ == '__main__': main()
