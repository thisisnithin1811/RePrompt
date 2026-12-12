"""Generate RePrompt icons (gradient rounded square with a 4-point sparkle) with no dependencies."""
import struct, zlib, sys, os

def png(size, path):
    rows = []
    r_corner = size * 0.22
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            # rounded-square mask (anti-aliased, 4x supersampling)
            cov = 0; star = 0
            for sy in (0.25, 0.75):
                for sx in (0.25, 0.75):
                    px, py = x + sx, y + sy
                    dx = max(r_corner - px, 0, px - (size - r_corner))
                    dy = max(r_corner - py, 0, py - (size - r_corner))
                    if dx * dx + dy * dy <= r_corner * r_corner:
                        cov += 1
                        u = abs(px - size / 2) / (size * 0.36)
                        v = abs(py - size / 2) / (size * 0.36)
                        if u ** 0.5 + v ** 0.5 <= 1: star += 1
            t = (x + y) / (2 * size)
            c1, c2 = (109, 93, 252), (180, 76, 240)
            bg = [round(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)]
            s = star / 4
            rgb = [round(bg[i] * (1 - s) + 255 * s) for i in range(3)]
            row += bytes(rgb + [round(255 * cov / 4)])
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 9)
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")
    open(path, "wb").write(data)



def make_ico(path, sizes=(16, 32, 48, 256)):
    """Windows .ico with embedded PNG images (supported since Vista)."""
    import tempfile
    pngs = []
    for s in sizes:
        tmp = os.path.join(tempfile.gettempdir(), f"_rp_icon_{s}.png")
        png(s, tmp)
        pngs.append((s, open(tmp, "rb").read()))
    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries, blobs = b"", b""
    for s, data in pngs:
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        blobs += data
    open(path, "wb").write(header + entries + blobs)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "extension/icons"
    for s in (16, 48, 128):
        png(s, os.path.join(out, f"icon{s}.png"))
    make_ico(os.path.join(os.path.dirname(out.rstrip("/\\")), "..", "desktop", "reprompt.ico"))
    print("ok")
