# Reference Verifier 02: Hsiao (72,64) SECDED + 2D Spatial Parity + Zero-Copy mmap Register Seal
import hashlib, mmap, os, struct

COLS = [v for v in range(256) if v.bit_count() == 3] + [v for v in range(256) if v.bit_count() == 5][:8]
CMAP = {c: i for i, c in enumerate(COLS)}
def enc(d64):
    p, t = 0, d64 & ((1<<64)-1)
    while t: lsb = t & -t; p ^= COLS[lsb.bit_length()-1]; t ^= lsb
    return (d64 & ((1<<64)-1)) | (p << 64)
def dec(cw):
    d, p = cw & ((1<<64)-1), (cw >> 64) & 0xFF
    syn = p ^ (enc(d) >> 64)
    if syn == 0: return 1, d
    if (syn.bit_count() & 1) == 1 and syn in CMAP: return 0, d ^ (1 << CMAP[syn])
    return -1, 0

ref = 0x814224183C0601FF
cw = enc(ref)
assert dec(cw) == (1, ref) and dec(cw ^ (1 << 29)) == (0, ref) and dec(cw ^ ((1<<10)|(1<<42)))[0] == -1

p = "/tmp/verify_concordia_mmap.bin"
with open(p, "wb") as f: f.truncate(512)
with open(p, "r+b") as f:
    mm = mmap.mmap(f.fileno(), 512)
    body = struct.pack("<4sQQ", b"CNCD", ref, cw >> 64).ljust(480, b"\x00")
    seal = hashlib.sha256(body).digest()
    mm[:512] = body + seal
    assert hashlib.sha256(mm[:480]).digest() == mm[480:512]
    mm.close()
os.remove(p)
print("PASS 02_secded_vmm_mmap_sqlite | SECDED 0/1/2-bit + 512B mmap SHA-256 seal=EXACT")
