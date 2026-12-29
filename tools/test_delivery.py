# Checks of 1.0.40: the 61 -> 62 patch, import of a hand-downloaded zip with no server, switching between the two download sources.
#   python tools/test_delivery.py <div.exe 1.0.0.61> [GameRemix.exe]     (works only in scratch/delivery)
import os, sys, shutil, hashlib, subprocess, threading, time, zipfile, http.server, glob
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
EXE = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'dist', 'build', 'GameRemix-rebuilt-from-release.exe'))
S = os.path.join(ROOT, 'scratch', 'delivery'); shutil.rmtree(S, ignore_errors=True)
GAME = os.path.join(S, 'game'); os.makedirs(GAME)
ENV = dict(os.environ, OGF_DATA=os.path.join(S, 'data'), OGF_LOCAL=os.path.join(S, 'local'), OGF_CACHE=os.path.join(S, 'cache'), OGF_DESKTOP=S,
           OGF_ASSETS_URL='http://127.0.0.1:9/', OGF_TEST_NOGUARD='1')   # port 9: no sets server, the built-in list must serve
bad = []
def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '  -- ' + str(detail)[-600:]))
    if not ok: bad.append(name)
def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()
def cli(*a):
    log = os.path.join(S, 'cli.log')
    r = subprocess.run([EXE, '--game', GAME, *a, '--log', log], env=ENV, capture_output=True, timeout=200)
    return r.returncode, open(log, encoding='utf-8-sig').read()

# 1. patch and back
exe = os.path.join(GAME, 'div.exe'); shutil.copy(sys.argv[1], exe); old = sha(exe)
rc, t = cli('--patch-exe')
check('patch 61 -> 62 gives the exact 1.0.0.62', rc == 0 and sha(exe) == 'cd9f7a07c7a605c21052b3517346c7a63083063fb491276a3e4c9836c9b42a67', t)
rc, t = cli('--revert-all')
check('revert all brings the own 1.0.0.61 back', sha(exe) == old, t)
open(exe, 'ab').write(b'x'); other = sha(exe)
rc, t = cli('--patch-exe')
check('a foreign exe is refused and not touched', rc != 0 and sha(exe) == other, t)

# 2. import a zip with no server
rc, t = cli('--assets', 'list')
check('no server: the built-in list has every set', t.count('ASSET id=') >= 15, t)
src = glob.glob(os.path.join(os.environ['LOCALAPPDATA'], 'GameRemix', 'cache', 'assets', 'divine-divinity', 'skin-c-*'))
man = open(os.path.join(ROOT, 'games', 'divine-divinity', 'manifests', 'skin-c.txt'), encoding='utf-8-sig').read()
files = [l[5:].split('|') for l in man.splitlines() if l.startswith('file=')]
have = {sha(p): p for d in src for p in glob.glob(os.path.join(d, '*'))}
zp = os.path.join(S, 'skin-c.zip')
with zipfile.ZipFile(zp, 'w') as z:
    for f in files: z.write(have[f[4]], f[1].replace('/', '__'))
    z.writestr('..\\..\\evil.exe', b'no'); z.writestr(files[0][1].replace('/', '__') + '.x', b'junk')
rc, t = cli('--assets', 'import', zp)
check('import takes exactly the files of the set', 'IMPORTED %d' % len(files) in t, t)
check('the imported files are the cache', len(glob.glob(os.path.join(S, 'cache', 'assets', 'divine-divinity', 'skin-c-*', '*'))) == len(files), t)

# 3. sources: a slow one hands over to the fast one, the part file continues
BODY = os.urandom(3 * 1024 * 1024); seen = []
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        start = int(self.headers.get('Range', 'bytes=0-').split('=')[1].split('-')[0]); seen.append((self.path, start))
        if self.path == '/dead': self.send_response(404); self.end_headers(); return
        self.send_response(206 if start else 200)
        if start: self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, len(BODY) - 1, len(BODY)))
        self.send_header('Content-Length', str(len(BODY) - start)); self.end_headers()
        try:
            if self.path == '/fast': self.wfile.write(BODY[start:]); return
            for i in range(start, len(BODY), 4096): self.wfile.write(BODY[i:i + 4096]); time.sleep(0.2)   # 20 KB/s
        except OSError: pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = 'http://127.0.0.1:%d' % srv.server_port
ps = os.path.join(S, 'src.ps1')
open(ps, 'w', encoding='utf-8-sig').write('''param($exe, $gh, $site, $part, $size)
$a = [Reflection.Assembly]::LoadFile($exe)
$m = $a.GetType('DDFixTool.Sources').GetMethod('Download')
$log = [Action[string]]{ param($s) Write-Host $s }
try { $m.Invoke($null, @($gh, $site, $part, [long]$size, $null, $null, $log)); 'DONE' } catch { $_.Exception.InnerException.Message; exit 1 }
''')
def sources(name, gh, site):
    part = os.path.join(S, name + '.part'); seen.clear()
    env = dict(ENV, OGF_SLOW_BPS=str(200 * 1024), OGF_SLOW_SEC='2', OGF_DATA=os.path.join(S, name))
    r = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ps, EXE, base + gh, base + site, part, str(len(BODY))], env=env, capture_output=True, timeout=120)
    ok = os.path.exists(part) and open(part, 'rb').read() == BODY
    return ok, list(seen), r.stdout.decode('cp866', 'replace')
ok, req, out = sources('slow', '/slow', '/fast')
check('slow source -> the other one, continued from the same place', ok and req[-1][0] == '/fast' and req[-1][1] > 0, (req, out))
ok, req, out = sources('dead', '/dead', '/fast')
check('dead source -> the other one', ok and req[-1][0] == '/fast', (req, out))
ok, req, out = sources('deadsite', '/fast', '/dead')
check('first source fine -> the second is never asked', ok and [r[0] for r in req] == ['/fast'], (req, out))
srv.shutdown()

# 4. a published offline pack, when built (tools/make_offline_packs.py), imports completely
for zp in glob.glob(os.path.join(ROOT, 'dist', 'offline', 'items-hd-*.zip')):
    with zipfile.ZipFile(zp) as z: n = len(z.namelist())
    rc, t = cli('--assets', 'import', zp)
    check('offline pack items-hd imports every file', 'IMPORTED %d' % n in t, t)
print('%d failed' % len(bad)); sys.exit(1 if bad else 0)
