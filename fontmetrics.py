"""Text width from the font file itself (pure Python, no Pillow): cmap (formats 4/12) + hmtx.

Used to wrap on-screen text by its real rendered width instead of a character count, so a title never
overflows the frame or gets cut after a fixed number of lines.
"""
import struct

_CACHE = {}


class Metrics:
    def __init__(self, path):
        data = open(path, "rb").read()
        num = struct.unpack(">H", data[4:6])[0]
        tables = {}
        for i in range(num):
            tag, _, off, length = struct.unpack(">4sIII", data[12 + 16 * i:28 + 16 * i])
            tables[tag.decode("latin-1")] = (off, length)
        off = tables["head"][0]
        self.upem = struct.unpack(">H", data[off + 18:off + 20])[0]
        off = tables["hhea"][0]
        n_hmetrics = struct.unpack(">H", data[off + 34:off + 36])[0]
        off = tables["hmtx"][0]
        self.adv = [struct.unpack(">H", data[off + 4 * i:off + 4 * i + 2])[0] for i in range(n_hmetrics)]
        self.cmap = self._cmap(data, tables["cmap"][0])
        space = self.cmap.get(32)
        self.default = self.adv[space] if space is not None and space < len(self.adv) else self.upem // 2

    @staticmethod
    def _cmap(data, base):
        n = struct.unpack(">H", data[base + 2:base + 4])[0]
        subs = []
        for i in range(n):
            pid, eid, off = struct.unpack(">HHI", data[base + 4 + 8 * i:base + 12 + 8 * i])
            fmt = struct.unpack(">H", data[base + off:base + off + 2])[0]
            subs.append((fmt, base + off, pid, eid))
        out = {}
        for fmt, o, _, _ in sorted(subs, key=lambda s: s[0] != 12):
            if fmt == 12:
                groups = struct.unpack(">I", data[o + 12:o + 16])[0]
                for g in range(groups):
                    start, end, gid = struct.unpack(">III", data[o + 16 + 12 * g:o + 28 + 12 * g])
                    for cp in range(start, min(end, start + 0x3000) + 1):
                        out.setdefault(cp, gid + cp - start)
                return out
            if fmt == 4:
                seg2 = struct.unpack(">H", data[o + 6:o + 8])[0]
                ends = o + 14; starts = ends + seg2 + 2; deltas = starts + seg2; ranges = deltas + seg2
                for s in range(seg2 // 2):
                    end = struct.unpack(">H", data[ends + 2 * s:ends + 2 * s + 2])[0]
                    start = struct.unpack(">H", data[starts + 2 * s:starts + 2 * s + 2])[0]
                    delta = struct.unpack(">h", data[deltas + 2 * s:deltas + 2 * s + 2])[0]
                    roff = struct.unpack(">H", data[ranges + 2 * s:ranges + 2 * s + 2])[0]
                    for cp in range(start, end + 1):
                        if cp == 0xFFFF: break
                        if roff == 0:
                            gid = (cp + delta) & 0xFFFF
                        else:
                            at = ranges + 2 * s + roff + 2 * (cp - start)
                            gid = struct.unpack(">H", data[at:at + 2])[0]
                            if gid: gid = (gid + delta) & 0xFFFF
                        if gid: out.setdefault(cp, gid)
                return out
        return out

    def width(self, text, size):
        total = 0
        for ch in text:
            gid = self.cmap.get(ord(ch))
            total += self.adv[min(gid, len(self.adv) - 1)] if gid is not None else self.default
        return total * size / self.upem


def measure(path):
    """Metrics for a font file, or None when the file cannot be parsed (callers fall back to an estimate)."""
    if path not in _CACHE:
        try: _CACHE[path] = Metrics(path)
        except Exception: _CACHE[path] = None
    return _CACHE[path]


def text_width(path, text, size):
    m = measure(path)
    return m.width(text, size) if m else len(text) * size * 0.56


def fit(path, text, max_width, size, max_lines=3, min_size=12):
    """Greedy word wrap by real width. Shrinks the size (never truncates) until it fits in max_lines.
    Returns (lines, size)."""
    words = " ".join(str(text).split()).split(" ")
    if words == [""]: return [], size
    s = size
    while True:
        lines, cur = [], ""
        for wd in words:
            trial = (cur + " " + wd).strip()
            if cur and text_width(path, trial, s) > max_width:
                lines.append(cur); cur = wd
            else:
                cur = trial
        if cur: lines.append(cur)
        widest = max(text_width(path, ln, s) for ln in lines)
        if (len(lines) <= max_lines and widest <= max_width) or s <= min_size:
            return balance(path, words, s, len(lines), widest), s
        s = max(min_size, int(s * 0.9))


def _greedy(path, words, size, limit):
    lines, cur = [], ""
    for wd in words:
        trial = (cur + " " + wd).strip()
        if cur and text_width(path, trial, size) > limit:
            lines.append(cur); cur = wd
        else:
            cur = trial
    if cur: lines.append(cur)
    return lines


def balance(path, words, size, n, limit):
    """Same number of lines, but the narrowest block that still fits: no orphan word on the last line."""
    if n <= 1: return _greedy(path, words, size, limit)
    lo, hi = max(text_width(path, w, size) for w in words), limit
    best = _greedy(path, words, size, limit)
    for _ in range(14):
        mid = (lo + hi) / 2
        trial = _greedy(path, words, size, mid)
        if len(trial) <= n: best, hi = trial, mid
        else: lo = mid
    return best
