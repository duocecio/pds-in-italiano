#!/usr/bin/env python3
"""PDS ITA - estrae e reinserisce i testi di Panzer Dragoon Saga (Saturn, PAL).

  python pds_ita.py estrai    "Disc 1 (Track 1).bin" [altri dischi...] testi.csv
  python pds_ita.py controlla testi.csv
  python pds_ita.py pubblica  testi.csv traduzione.csv      versione senza il testo inglese
  python pds_ita.py applica   "Disc 1 (Track 1).bin" testi.csv "Disc 1 ITA (Track 1).bin"
  python pds_ita.py tutti     testi_ita.csv       crea "PDS ITA Disc 1..4" accanto agli originali
  python pds_ita.py xdelta    testi_ita.csv       come "tutti", piu' le patch .xdelta da distribuire
  python pds_ita.py font      "Disc 1 (Track 1).bin" font.png      anteprima accenti

Servono immagini BIN grezze (2352 byte/settore). L'originale non viene mai modificato.
Solo Python 3.8+, nessuna libreria. Non contiene dati del gioco.

Formati ricavati dalla documentazione di yaz0r/Azel (MIT) e FreakItOut/pds-auf-deutsch.
"""
import csv, hashlib, os, re, shutil, struct, sys, zlib
from collections import Counter

RAW, DATI = 2352, 2048
FONT, BASE_FONT = "ASCII.CGZ", 0xC60          # font 8x16, 4 bit per pixel, 64 byte a carattere
FILM, IND_FILM = "MOVIE.DAT", 0x00250000      # sottotitoli dei filmati e indirizzo di caricamento
# Il font ha solo i caratteri 0x20-0x7F: gli accenti occupano simboli che il gioco non usa.
SLOT = {"à": "^", "è": "~", "é": "[", "ì": "|", "ò": "`", "ù": "]", "È": "{"}
SEMPLICI = {"’": "'", "‘": "'", "“": '"', "”": '"', "…": "...", "–": "-", "—": "-", "\u00a0": " ",
            "À": "A'", "É": "E'", "Ì": "I'", "Ò": "O'", "Ù": "U'"}
SALTA = (".CPK", ".PCM", ".SND", ".CGZ", ".TON", ".SEQ", ".AIF")
CAMPI = ["tipo", "id", "file", "copie", "inglese", "max", "italiano"]


class Errore(Exception):
    pass


# ---------------------------------------------------------------- disco
class Disco:
    def __init__(self, percorso, scrivi=False):
        self.f = open(percorso, "r+b" if scrivi else "rb")
        s = self.settore(16)
        if len(s) < RAW or s[:12] != b"\0" + b"\xff" * 10 + b"\0" or s[15] != 1 or s[17:22] != b"CD001":
            raise Errore(f"{percorso}: non e' una traccia dati BIN grezza (2352 byte/settore, Mode 1).")
        self.file = {}
        self._cartella(*struct.unpack("<I4xI", s[16 + 158:16 + 170]), set())

    def settore(self, n):
        self.f.seek(n * RAW)
        return self.f.read(RAW)

    def leggi(self, lba, dim):
        return b"".join(self.settore(lba + i)[16:16 + DATI] for i in range(-(-dim // DATI)))[:dim]

    def _cartella(self, lba, dim, visti):
        if lba in visti:
            return
        visti.add(lba)
        d, p = self.leggi(lba, dim), 0
        while p + 34 <= len(d):
            n = d[p]
            if n == 0:
                p = (p // DATI + 1) * DATI
                continue
            ext, sz = struct.unpack("<I4xI", d[p + 2:p + 14])
            nome = d[p + 33:p + 33 + d[p + 32]]
            if nome not in (b"\0", b"\1"):
                if d[p + 25] & 2:
                    self._cartella(ext, sz, visti)
                else:
                    self.file[nome.decode("latin1").split(";")[0].upper()] = (ext, sz, lba + p // DATI, p % DATI)
            p += n

    def prendi(self, nome):
        if nome not in self.file:
            raise Errore(f"{nome} non trovato nel disco.")
        return self.leggi(*self.file[nome][:2])

    def scrivi_settore(self, n, dati):
        s = bytearray(self.settore(n))
        s[16:16 + DATI] = dati
        self.f.seek(n * RAW)
        self.f.write(sigilla(s))

    def scrivi(self, nome, nuovo):
        lba, dim, dlba, doff = self.file[nome]
        spazio = -(-dim // DATI) * DATI
        if len(nuovo) > spazio:
            raise Errore(f"{nome}: {len(nuovo)} byte, spazio disponibile {spazio}.")
        vecchio = self.leggi(lba, spazio)
        nuovo_p = nuovo + (vecchio[len(nuovo):] if len(nuovo) == dim else bytes(spazio - len(nuovo)))
        n = 0
        for i in range(0, spazio, DATI):
            if nuovo_p[i:i + DATI] != vecchio[i:i + DATI]:
                self.scrivi_settore(lba + i // DATI, nuovo_p[i:i + DATI])
                n += 1
        if len(nuovo) != dim:
            d = bytearray(self.settore(dlba)[16:16 + DATI])
            d[doff + 10:doff + 18] = struct.pack("<I", len(nuovo)) + struct.pack(">I", len(nuovo))
            self.scrivi_settore(dlba, d)
            n += 1
        return n


# ------------------------------------------------- codici EDC/ECC del settore (servono su Saturn vera)
EDC_T, F2, B2 = [], [0] * 256, [0] * 256
for _i in range(256):
    _e = _i
    for _ in range(8):
        _e = (_e >> 1) ^ (0xD8018001 if _e & 1 else 0)
    EDC_T.append(_e)
    _j = (_i << 1) ^ (0x11D if _i & 0x80 else 0)
    F2[_i], B2[_i ^ _j] = _j, _i


def _parita(s, magg, minn, mult, inc, dest):
    dim = magg * minn
    for m in range(magg):
        k, a, b = (m >> 1) * mult + (m & 1), 0, 0
        for _ in range(minn):
            t = s[12 + k]
            k += inc
            if k >= dim:
                k -= dim
            a = F2[a ^ t]
            b ^= t
        a = B2[F2[a] ^ b]
        s[dest + m], s[dest + m + magg] = a, a ^ b


def sigilla(s):
    e = 0
    for x in s[:0x810]:
        e = (e >> 8) ^ EDC_T[(e ^ x) & 255]
    s[0x810:0x814] = struct.pack("<I", e)
    s[0x814:0x81C] = bytes(8)
    _parita(s, 86, 24, 2, 86, 0x81C)
    _parita(s, 52, 43, 86, 88, 0x8C8)
    return bytes(s)


# ---------------------------------------------------------------- compressione CGZ
def espandi(src):
    out, p, bit, desc = bytearray(), 0, 8, 0

    def b():
        nonlocal p, bit, desc
        if bit == 8:
            desc, bit = src[p], 0
            p += 1
        r = desc >> bit & 1
        bit += 1
        return r
    while True:
        if b():
            out.append(src[p]); p += 1
            continue
        if b():
            c = src[p] | src[p + 1] << 8; p += 2
            if c == 0:
                return bytes(out)
            off, n = (c >> 3) - 0x2000, c & 7
            if n:
                n += 2
            else:
                n = src[p] + 1; p += 1
        else:
            n = b() << 1
            n = (n | b()) + 2
            off = src[p] - 256; p += 1
        for _ in range(n):
            i = len(out) + off
            out.append(out[i] if i >= 0 else 0)


def comprimi(d):
    d, N = bytes(d), len(d)

    def cerca(i, fin, tetto):
        L, pos = 0, -1
        tetto = min(tetto, N - i)
        while L < tetto:
            j = d.rfind(d[i:i + L + 1], max(0, i - fin), i + L)
            if j < 0:
                break
            while L < tetto and d[j + L] == d[i + L]:
                L += 1
            pos = j
        return L, pos
    costo, scelta = [0] * (N + 1), [None] * N
    for i in range(N - 1, -1, -1):                      # cammino di costo minimo, in bit
        best, sc = costo[i + 1] + 9, None
        L, j = cerca(i, 256, 5)
        for n in range(2, L + 1):
            if costo[i + n] + 12 < best:
                best, sc = costo[i + n] + 12, (0, n, j - i)
        L, j = cerca(i, 0x1FFF, 256)
        for n in range(3, L + 1):
            c = costo[i + n] + (18 if n <= 9 else 26)
            if c < best:
                best, sc = c, (1, n, j - i)
        costo[i], scelta[i] = best, sc
    out, st = bytearray(), [0, 8]

    def b(*v):
        for x in v:
            if st[1] == 8:
                st[:] = [len(out), 0]
                out.append(0)
            out[st[0]] |= x << st[1]
            st[1] += 1
    i = 0
    while i < N:
        if scelta[i] is None:
            b(1); out.append(d[i]); i += 1
            continue
        t, n, off = scelta[i]
        if t == 0:
            b(0, 0, (n - 2) >> 1, (n - 2) & 1); out.append(off + 256)
        else:
            b(0, 1)
            c = (off + 0x2000) << 3 | (n - 2 if n <= 9 else 0)
            out.extend((c & 255, c >> 8))
            if n > 9:
                out.append(n - 1)
        i += n
    b(0, 1); out.extend(b"\0\0")
    return bytes(out)


# ---------------------------------------------------------------- font
def glifo(f, c):
    o = BASE_FONT + (ord(c) - 32) * 64
    return [[v for x in f[o + r * 4:o + r * 4 + 4] for v in (x >> 4, x & 15)] for r in range(16)]


def metti(f, c, g):
    o = BASE_FONT + (ord(c) - 32) * 64
    f[o:o + 64] = bytes(r[i] << 4 | r[i + 1] for r in g for i in (0, 2, 4, 6))


def cima(g):
    return next((i for i, r in enumerate(g) if any(r)), 16)


def accento(g, acuto):
    """Accento di 2 righe piu' contorno, subito sopra la lettera (8 = bianco, 15 = contorno nero)."""
    y = max(0, cima(g) - 2)
    pix = {(y, 2), (y, 3), (y + 1, 3), (y + 1, 4)}
    if acuto:
        pix = {(r, 6 - c) for r, c in pix}
    for r, c in pix:
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if 0 <= r + dr < 16 and not g[r + dr][c + dc]:
                    g[r + dr][c + dc] = 15
    for r, c in pix:
        g[r][c] = 8


def font_italiano(orig):
    f = bytearray(orig)
    if len(f) < BASE_FONT + 96 * 64:
        raise Errore("ASCII.CGZ: dimensione inattesa.")
    for c, base, acuto in (("à", "a", 0), ("è", "e", 0), ("é", "e", 1), ("ò", "o", 0), ("ù", "u", 0), ("ì", "i", 0)):
        g = glifo(orig, base)
        if c == "ì":                                   # via il puntino, asta piu' alta di 2 righe
            g = [[0] * 8 for _ in range(4)] + [[0, 0, 15, 15, 15, 15, 0, 0]] + g[7:11] + [g[10][:], g[10][:]] + g[11:]
        accento(g, acuto)
        metti(f, SLOT[c], g)
    g = glifo(orig, "E")                               # E piu' bassa di 3 righe, stanghetta centrale intatta
    g = [[0] * 8 for _ in range(3)] + [r for i, r in enumerate(g) if i not in (4, 10, 12)]
    accento(g, 0)
    metti(f, SLOT["È"], g)
    return bytes(f)


def salva_png(f, nome, scala=4):
    righe = ["".join(map(chr, range(a, a + 16))) for a in range(32, 128, 16)] + ["a^e~e[i|o`u]E{"]
    W, H = 16 * 9 * scala, len(righe) * 18 * scala
    img = [[70] * W for _ in range(H)]
    for y, s in enumerate(righe):
        for x, c in enumerate(s):
            for r, riga in enumerate(glifo(f, c)):
                for k, v in enumerate(riga):
                    if v:
                        for a in range(scala):
                            for b in range(scala):
                                img[(y * 18 + r) * scala + a][(x * 9 + k) * scala + b] = \
                                    0 if v == 15 else max(60, min(255, (15 - v) * 36))
    p = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    with open(nome, "wb") as o:
        o.write(b"\x89PNG\r\n\x1a\n" + p(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 0, 0, 0, 0))
                + p(b"IDAT", zlib.compress(b"".join(b"\0" + bytes(r) for r in img))) + p(b"IEND", b""))


# ---------------------------------------------------------------- testi
RE_STR = re.compile(rb"(?<![\x20-\x7e\n])[\x20-\x7e\n]{2,}(?=\0)")
RE_FORM = re.compile(r"%[-+0# ]*\d*(?:\.\d+)?l?(?:[ac]\d|[a-zA-Z%])")
CORTI = {"OK", "Yes", "No", "YES", "NO", "Buy", "Sell", "Use", "Exit", "EXIT"}


def sembra_testo(t):
    if t.strip() in CORTI:
        return True
    if len(t) < 4 or not re.search(r"[A-Za-z]{3}", t) or re.fullmatch(r"\s*[\w.]+\.[A-Z0-9]{2,3}\s*", t):
        return False
    return sum(c.isalnum() or c in " \n.,!?'\"-:%()" for c in t) >= len(t) * 0.85


def stringhe(d):
    for m in RE_STR.finditer(d):
        t = m[0].decode("ascii")
        if sembra_testo(t):
            yield m.start(), t


def sottotitoli(d):
    """Record da 8 byte: inizio, fine, puntatore. FFFF chiude un filmato."""
    i, film, n, ris = 0, 0, 0, []
    while i + 8 <= len(d):
        if d[i:i + 2] == b"\xff\xff":
            film, n, i = film + 1, 0, i + 8
            continue
        o = struct.unpack(">I", d[i + 4:i + 8])[0] - IND_FILM
        if not 0 <= o < len(d):
            break
        fine = d.find(b"\0", o)
        if fine < 0:
            raise Errore(f"{FILM}: struttura inattesa.")
        n += 1
        ris.append((f"f{film:02}-{n:03}", i + 4, o, d[o:fine]))
        i += 8
    if not ris or min(r[2] for r in ris) < i:
        raise Errore(f"{FILM}: struttura inattesa.")
    return ris


def esc(t):
    return t.replace("\\", "\\\\").replace("\n", "\\n")


def unesc(t):
    return re.sub(r"\\(.)", lambda m: "\n" if m[1] == "n" else m[1], t)


def codifica(t):
    for a, b in SEMPLICI.items():
        t = t.replace(a, b)
    vietati = sorted({c for c in t if c in SLOT.values() or not (c in SLOT or c == "\n" or " " <= c <= "~")})
    if vietati:
        raise ValueError("caratteri non disponibili: " + " ".join(vietati))
    return "".join(SLOT.get(c, c) for c in t).encode("ascii")


def chiave(t):
    """Impronta del testo inglese: permette di distribuire la traduzione senza il testo originale."""
    return hashlib.sha1(t.encode("latin1")).hexdigest()[:16]


def file_testo(disco):
    return [n for n in sorted(disco.file) if n not in (FILM, FONT) and not n.endswith(SALTA)]


def leggi_csv(nome):
    with open(nome, encoding="utf-8-sig", newline="") as f:
        testa = f.readline()
        f.seek(0)
        r = csv.DictReader(f, delimiter=";" if testa.count(";") >= testa.count(",") else ",")
        if not r.fieldnames or not ({"tipo", "italiano"} <= set(r.fieldnames)
                                    and {"inglese", "chiave"} & set(r.fieldnames)):
            raise Errore(f"{nome}: colonne non riconosciute.")
        return [{k.lstrip("\ufeff"): v or "" for k, v in x.items() if k} for x in r]


def esamina(righe):
    """Ritorna {(tipo, chiave): bytes italiani} ed elenco problemi."""
    ok, prob = {}, []
    film_max = max((len(unesc(r["inglese"])) if "inglese" in r else int(r["max"])
                    for r in righe if r["tipo"] == "film"), default=0)
    for r in righe:
        if not r["italiano"].strip():
            continue
        en = unesc(r["inglese"]) if "inglese" in r else None
        it, dove = unesc(r["italiano"]), r.get("id") or r.get("chiave") or en[:30]
        try:
            b = codifica(it)
        except ValueError as e:
            prob.append(f"{dove}: {e}")
            continue
        limite = film_max if r["tipo"] == "film" else len(en) if en is not None else int(r["max"])
        if len(b) > limite:
            prob.append(f"{dove}: {len(b)}/{limite} (+{len(b) - limite})  {r['italiano']}")
        elif en is not None and sorted(RE_FORM.findall(en)) != sorted(RE_FORM.findall(it)):
            prob.append(f"{dove}: i codici come %s o %d devono restare uguali  {r['italiano']}")
        else:
            ok[r["tipo"], r["chiave"] if en is None else chiave(en)] = b
    return ok, prob


# ---------------------------------------------------------------- comandi
def estrai(dischi, dst):
    if os.path.exists(dst):
        raise Errore(f"{dst} esiste gia': non lo sovrascrivo.")
    film, testi, slot = {}, {}, Counter()
    for p in dischi:
        d = Disco(p)
        for id_, _, _, b in sottotitoli(d.prendi(FILM)):
            t = b.decode("latin1")
            film.setdefault(t, [id_, FILM, 0])[2] += 1
        for nome in file_testo(d):
            for _, t in stringhe(d.prendi(nome)):
                v = testi.setdefault(t, [f"t{len(testi) + 1:05}", [], 0])
                v[2] += 1
                if nome not in v[1]:
                    v[1].append(nome)
        print(f"{os.path.basename(p)}: {len(d.file)} file letti")
    for t in list(film) + list(testi):
        slot.update(c for c in t if c in SLOT.values())
    with open(dst, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(CAMPI)
        lim = max(map(len, film))
        for t, (i, n, c) in film.items():
            w.writerow(["film", i, n, c, esc(t), lim, ""])
        for t, (i, n, c) in testi.items():
            w.writerow(["testo", i, " ".join(n), c, esc(t), len(t), ""])
    print(f"{len(film)} sottotitoli e {len(testi)} testi diversi -> {dst}")
    if slot:
        print("Nota: il gioco contiene gia' questi simboli, usati qui per gli accenti:", dict(slot))


def controlla(src):
    righe = leggi_csv(src)
    ok, prob = esamina(righe)
    print("\n".join(prob))
    print(f"Tradotte {sum(bool(r['italiano'].strip()) for r in righe)}/{len(righe)}, da correggere {len(prob)}")
    return bool(prob)


def pubblica(src, dst):
    """Copia il CSV tenendo solo le righe tradotte e togliendo il testo inglese."""
    righe = leggi_csv(src)
    if esamina(righe)[1]:
        raise Errore("Ci sono righe da correggere: usa prima 'controlla'.")
    n = 0
    with open(dst, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["tipo", "id", "chiave", "file", "max", "italiano"])
        for r in righe:
            if r["italiano"].strip():
                w.writerow([r["tipo"], r["id"], chiave(unesc(r["inglese"])), r["file"], r["max"], r["italiano"]])
                n += 1
    print(f"{n} righe -> {dst}")


def nuovi_film(d, tr):
    """Riscrive tutti i sottotitoli di seguito e aggiorna i puntatori: conta lo spazio totale."""
    rec = sottotitoli(d)
    a, z = min(r[2] for r in rec), max(r[2] + len(r[3]) + 1 for r in rec)
    while z < len(d) and d[z] == 0:
        z += 1
    usati = bytearray(z - a)
    for _, _, o, b in rec:
        usati[o - a:o - a + len(b)] = b"\1" * len(b)
    if any(x and not u for x, u in zip(d[a:z], usati)):
        raise Errore(f"{FILM}: ci sono dati sconosciuti fra i sottotitoli, mi fermo.")
    out, pos, area, n = bytearray(d), {}, bytearray(), 0
    for _, p, _, b in rec:
        nuovo = tr.get(("film", chiave(b.decode("latin1"))), b)
        n += nuovo is not b
        if nuovo not in pos:
            pos[nuovo] = a + len(area)
            area += nuovo + b"\0"
        out[p:p + 4] = struct.pack(">I", IND_FILM + pos[nuovo])
    if len(area) > z - a:
        raise Errore(f"Sottotitoli troppo lunghi in totale: {len(area)} byte su {z - a}. Accorciane alcuni.")
    out[a:z] = area + bytes(z - a - len(area))
    return bytes(out), n


def applica(src, csvf, dst):
    if os.path.exists(dst):
        raise Errore(f"{dst} esiste gia': non lo sovrascrivo.")
    tr, prob = esamina(leggi_csv(csvf))
    if prob:
        print("\n".join(prob))
        raise Errore(f"{len(prob)} righe da correggere: non ho creato niente.")
    if not tr:
        raise Errore("Nessuna riga tradotta.")
    o = Disco(src)
    s = o.settore(16)
    if sigilla(bytearray(s)) != s:
        raise Errore("I codici di controllo del disco originale non tornano: rifai il dump.")
    # prima calcola tutto, poi scrive
    nuovi, film = {}, 0
    if any(k[0] == "film" for k in tr):
        nuovi[FILM], film = nuovi_film(o.prendi(FILM), tr)
    n = 0
    for nome in file_testo(o):
        d = o.prendi(nome)
        x = bytearray(d)
        for off, t in stringhe(d):
            b = tr.get(("testo", chiave(t)))
            if b is not None:
                x[off:off + len(t)] = b.ljust(len(t), b"\0")
                n += 1
        if x != d:
            nuovi[nome] = bytes(x)
    print("Preparo il font...")
    f = font_italiano(espandi(o.prendi(FONT)))
    nuovi[FONT] = comprimi(f)
    if espandi(nuovi[FONT]) != f:
        raise Errore("Verifica del font fallita.")
    for nome, x in nuovi.items():
        if len(x) > -(-o.file[nome][1] // DATI) * DATI:
            raise Errore(f"{nome}: non entra nello spazio originale.")
    shutil.copyfile(src, dst)
    c = Disco(dst, True)
    sett = sum(c.scrivi(nome, x) for nome, x in nuovi.items())
    c.f.close()
    c = Disco(dst)
    if any(c.prendi(nome) != x for nome, x in nuovi.items()):
        raise Errore("Rilettura fallita: non usare il file creato.")
    print(f"Creato {dst}: {film} sottotitoli, {n} testi, {len(nuovi)} file, {sett} settori. Rilettura OK.")
    cartella, base = os.path.dirname(os.path.abspath(src)), os.path.basename(src).encode()
    for c in sorted(os.listdir(cartella)):              # .cue gia' pronto, con le altre tracce originali
        if c.lower().endswith(".cue"):
            with open(os.path.join(cartella, c), "rb") as fc:
                testo = fc.read()
            nuovo_cue = os.path.splitext(dst)[0] + ".cue"
            if b'"' + base + b'"' in testo and not os.path.exists(nuovo_cue):
                with open(nuovo_cue, "wb") as fc:
                    fc.write(testo.replace(b'"' + base + b'"', b'"' + os.path.basename(dst).encode() + b'"'))
                print(f"Creato {nuovo_cue}: apri questo nell'emulatore.")
                break


def varint(n):
    r = [n & 127]
    while n > 127:
        n >>= 7
        r.append(n & 127 | 128)
    return bytes(reversed(r))


def crea_xdelta(vecchio, nuovo, dst):
    """Patch VCDIFF (RFC 3284) con somma Adler-32, leggibile da xdelta3 e Delta Patcher."""
    FIN = RAW * 1780                                   # circa 4 MB, settori interi
    if os.path.getsize(vecchio) != os.path.getsize(nuovo):
        raise Errore("Le due immagini hanno dimensioni diverse.")
    h, pos = hashlib.sha1(), 0
    with open(vecchio, "rb") as fa, open(nuovo, "rb") as fb, open(dst, "wb") as o:
        o.write(b"\xd6\xc3\xc4\0\0")
        while True:
            a, b = fa.read(FIN), fb.read(FIN)
            if not b:
                break
            h.update(a)
            tratti = []                                # zone cambiate [inizio, fine)
            if a != b:
                for i in range(0, len(b), 16):
                    if a[i:i + 16] != b[i:i + 16]:
                        if tratti and i - tratti[-1][1] < 32:
                            tratti[-1][1] = min(i + 16, len(b))
                        else:
                            tratti.append([i, min(i + 16, len(b))])
            dati, istr, ind, p = bytearray(), bytearray(), bytearray(), 0
            for x, y in tratti + [[len(b), len(b)]]:
                if x > p:
                    istr += b"\x13" + varint(x - p)    # COPY dallo stesso punto dell'originale
                    ind += varint(p)
                if y > x:
                    istr += b"\x01" + varint(y - x)    # ADD
                    dati += b[x:y]
                p = y
            corpo = (varint(len(b)) + b"\0" + varint(len(dati)) + varint(len(istr)) + varint(len(ind))
                     + struct.pack(">I", zlib.adler32(b)) + dati + istr + ind)
            o.write(b"\x05" + varint(len(a)) + varint(pos) + varint(len(corpo)) + corpo)
            pos += len(a)
    return h.hexdigest()


LEGGIMI = """PANZER DRAGOON SAGA - TRADUZIONE ITALIANA
Patch per Sega Saturn, versione europea (PAL), 4 dischi

Patch realizzata da duocecio (mi trovate così su tutti i social).

Non ho avuto l'occasione di testarla a fondo, quindi mi piacerebbe ricevere
tanti feedback: se trovate errori, scrivetemi o segnalateli qui:
https://github.com/5z9phgs8v7-cmd/pds-in-italiano/issues

Buon gioco a tutti i miei amichetti italiani che odiano i giochi mainstream
e vogliono il niche!

COSA SERVE
- I tuoi 4 dischi PAL in formato BIN/CUE a tracce separate
- Delta Patcher (Windows, Linux) o un altro programma xdelta

COME SI APPLICA (ripeti per ogni disco)
1. Fai una copia della cartella del disco: la patch si applica alla copia.
2. Apri Delta Patcher.
3. "Original file": scegli il file (Track 1).bin del disco.
4. "XDelta patch": scegli la patch con lo stesso numero di disco.
5. Premi "Apply patch".
6. Il file finale deve avere lo stesso nome della traccia 1 originale:
   se il programma ne ha creato uno con un altro nome, togli dalla copia
   la vecchia traccia 1 e rinomina quello nuovo.
7. Apri il file .cue della copia. Le tracce 2, 3 e 4 non cambiano.

Inizia una nuova partita o usa un salvataggio del gioco: i salvataggi rapidi
dell'emulatore conservano i testi inglesi.

SE DA' ERRORE
La patch funziona solo su immagini identiche a queste (SHA-1 della traccia 1):
{sha}

CREDITI
Patch e revisione dei testi: duocecio
Ricerca tecnica: FreakItOut (pds-auf-deutsch) e yaz0r (Azel).
Traduzione amatoriale e gratuita, non collegata a SEGA. Non distribuire i
dischi del gioco, originali o tradotti: solo le patch.

Traduzione e revisione dei testi effettuate con l'aiuto dell'IA (Claude).
"""


def xdelta(csvf):
    fatti = tutti(csvf)
    cart = os.path.join(os.getcwd(), "PATCH ITA")
    os.makedirs(cart, exist_ok=True)
    sha = []
    for n, src, dst in fatti:
        f = os.path.join(cart, f"PDS ITA Disc {n}.xdelta")
        sha.append(f"  Disco {n}: {crea_xdelta(src, dst, f)}")
        print(f"Creata {f} ({os.path.getsize(f) // 1024} KB)")
    with open(os.path.join(cart, "LEGGIMI.txt"), "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(LEGGIMI.format(sha="\n".join(sha)))
    print("\n".join(["SHA-1 degli originali:"] + sha))
    print(f"\nFATTO. Le patch da distribuire sono nella cartella: {cart}")


def tutti(csvf):
    """Cerca le tracce 1 nella cartella corrente, in quella superiore e nelle cartelle vicine."""
    trovati = {}
    for base in (os.getcwd(), os.path.dirname(os.getcwd())):
        for cart in [base] + [os.path.join(base, x) for x in sorted(os.listdir(base))]:
            if os.path.isdir(cart):
                for n in sorted(os.listdir(cart)):
                    m = re.search(r"\(Disc (\d)\).*\(Track 0?1\)\.bin$", n, re.I)
                    if m:
                        trovati.setdefault(int(m[1]), os.path.join(cart, n))
    if not trovati:
        raise Errore("Nessun file '(Disc N) (Track 1).bin' trovato qui vicino.")
    fatti = []
    for n, src in sorted(trovati.items()):
        dst = os.path.join(os.path.dirname(src), f"PDS ITA Disc {n}.bin")
        for v in (dst, dst[:-4] + ".cue"):          # solo i file creati da questo programma
            if os.path.exists(v):
                os.remove(v)
        print(f"--- Disco {n}")
        applica(src, csvf, dst)
        fatti.append((n, src, dst))
    print(f"Finito: {len(trovati)} dischi.")
    return fatti


def main(a):
    if len(a) >= 3 and a[0] == "estrai":
        return estrai(a[1:-1], a[-1])
    if len(a) == 2 and a[0] == "controlla":
        return controlla(a[1])
    if len(a) == 3 and a[0] == "pubblica":
        return pubblica(*a[1:])
    if len(a) == 4 and a[0] == "applica":
        return applica(*a[1:])
    if len(a) == 2 and a[0] == "tutti":
        tutti(a[1])
        return 0
    if len(a) == 2 and a[0] == "xdelta":
        return xdelta(a[1])
    if len(a) == 3 and a[0] == "font":
        return salva_png(font_italiano(espandi(Disco(a[1]).prendi(FONT))), a[2])
    print(__doc__)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (Errore, OSError) as e:
        sys.exit(f"ERRORE: {e}")
