"""AES-128 w Pythonie: S-box, harmonogram klucza i jego odwrocenie, szyfrowanie (wzorzec do sprawdzenia RTL).
Bajt 0 bloku = bity [127:120] w RTL; indeks bajtu i = 4*kolumna + wiersz."""
import numpy as np


def _make_sbox():
    def mul(a, b):
        r = 0
        while b:
            if b & 1:
                r ^= a
            a = ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1
            b >>= 1
        return r
    inv = [0] * 256
    for x in range(1, 256):
        inv[x] = next(y for y in range(1, 256) if mul(x, y) == 1)
    s = []
    for x in range(256):
        b = inv[x]
        s.append(b ^ ((b << 1 | b >> 7) & 0xFF) ^ ((b << 2 | b >> 6) & 0xFF)
                 ^ ((b << 3 | b >> 5) & 0xFF) ^ ((b << 4 | b >> 4) & 0xFF) ^ 0x63)
    return np.array(s, dtype=np.uint8)


SBOX = _make_sbox()
INV_SBOX = np.argsort(SBOX).astype(np.uint8)
HW = np.array([bin(x).count("1") for x in range(256)], dtype=np.uint8)
RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36]
# ShiftRows: bajt wyjsciowy i pochodzi z bajtu SHIFT[i] stanu wejsciowego
SHIFT = np.array([4 * ((c + r) % 4) + r for c in range(4) for r in range(4)])
INV_SHIFT = np.argsort(SHIFT)  # bajt j stanu przechodzi na pozycje INV_SHIFT[j]


def expand_key(key):
    """key: 16 bajtow -> lista 11 kluczy rundowych (po 16 bajtow)."""
    rk = [list(key)]
    for r in range(10):
        p = rk[-1]
        t = [SBOX[p[13]] ^ RCON[r], SBOX[p[14]], SBOX[p[15]], SBOX[p[12]]]
        w = []
        for c in range(4):
            t = [p[4 * c + k] ^ t[k] for k in range(4)]
            w += t
        rk.append([int(x) for x in w])
    return rk


def invert_key_schedule(k10):
    """Klucz 10. rundy -> klucz glowny (harmonogram w przod jest odwracalny)."""
    k = [int(x) for x in k10]
    for r in range(9, -1, -1):
        prev = [0] * 16
        for c in (3, 2, 1):
            for b in range(4):
                prev[4 * c + b] = k[4 * c + b] ^ k[4 * (c - 1) + b]
        t = [SBOX[prev[13]] ^ RCON[r], SBOX[prev[14]], SBOX[prev[15]], SBOX[prev[12]]]
        for b in range(4):
            prev[b] = k[b] ^ int(t[b])
        k = prev
    return k


def _xtime(a):
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1


def encrypt(pt, key):
    rk = expand_key(key)
    s = [p ^ k for p, k in zip(pt, rk[0])]
    for r in range(1, 11):
        s = [int(SBOX[s[SHIFT[i]]]) for i in range(16)]
        if r < 10:
            m = []
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                t = a[0] ^ a[1] ^ a[2] ^ a[3]
                m += [a[i] ^ t ^ _xtime(a[i] ^ a[(i + 1) % 4]) for i in range(4)]
            s = m
        s = [x ^ k for x, k in zip(s, rk[r])]
    return s


if __name__ == "__main__":  # samosprawdzenie: FIPS-197 C.1
    key = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
    ct = encrypt(bytes.fromhex("00112233445566778899aabbccddeeff"), key)
    assert bytes(ct).hex() == "69c4e0d86a7b0430d8cdb78070b4c55a"
    assert invert_key_schedule(expand_key(key)[10]) == list(key)
    print("aes.py OK")
