# Makes games/divine-divinity/payload/patch/exe1061.bin: the delta 1.0.0.61 -> 1.0.0.62 applied by src/ExePatch.cs.
# Usage: python tools/make_exe_delta.py <div.exe 1.0.0.61> <div.exe 1.0.0.62>. The result contains game code: it is never committed.
import sys, os, gzip, struct, hashlib
OLD_SHA = '90599ac1c2f9cc48bf83aedb9850ba5b487b487e286d3b26c6e7967f0d928e68'
NEW_SHA = 'cd9f7a07c7a605c21052b3517346c7a63083063fb491276a3e4c9836c9b42a67'
K = 16

def make(a, b):
    idx = {}
    for i in range(len(a) - K + 1):
        l = idx.setdefault(a[i:i + K], [])
        if len(l) < 8: l.append(i)
    ops, add, i = [], bytearray(), 0
    def flush():
        if add:
            ops.append(struct.pack('<Bi', 2, len(add)) + bytes(add)); add.clear()
    while i < len(b):
        best = 0
        for j in idx.get(b[i:i + K], ()):
            n = K
            while i + n < len(b) and j + n < len(a) and a[j + n] == b[i + n]: n += 1
            if n > best: best, at = n, j
        if best:
            flush(); ops.append(struct.pack('<Bii', 1, at, best)); i += best
        else:
            add.append(b[i]); i += 1
    flush()
    return b'GRD1' + hashlib.sha256(a).digest() + hashlib.sha256(b).digest() + struct.pack('<i', len(b)) + b''.join(ops) + b'\0'

def apply(a, d):
    assert d[:4] == b'GRD1'
    o, p = bytearray(), 72
    while d[p]:
        if d[p] == 1:
            off, n = struct.unpack_from('<ii', d, p + 1); o += a[off:off + n]; p += 9
        else:
            n = struct.unpack_from('<i', d, p + 1)[0]; o += d[p + 5:p + 5 + n]; p += 5 + n
    return bytes(o)

if __name__ == '__main__':
    a, b = (open(f, 'rb').read() for f in sys.argv[1:3])
    assert hashlib.sha256(a).hexdigest() == OLD_SHA, 'first file is not 1.0.0.61'
    assert hashlib.sha256(b).hexdigest() == NEW_SHA, 'second file is not 1.0.0.62'
    d = make(a, b)
    assert apply(a, d) == b
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'games', 'divine-divinity', 'payload', 'patch', 'exe1061.bin')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'wb').write(gzip.compress(d, 9, mtime=0))
    print('delta', os.path.getsize(out), 'bytes ->', os.path.normpath(out))
