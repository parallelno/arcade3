"""Compile the 50 Hz YM6 tracks into pairs of 16 KiB RAM-disk windows."""
import struct
from pathlib import Path


WINDOW = 0x4000
REGISTERS = 11
PAGE_FRAMES = (WINDOW - 1) // REGISTERS


def read_ym(path):
    data = path.read_bytes()
    header = struct.Struct(">12sIIHIHIH")
    magic, count, flags, drums, clock, rate, loop, extra = header.unpack_from(data)
    if (magic, flags, drums, clock, rate, loop) != (b"YM6!LeOnArD!", 0, 0, 1750000, 50, 0):
        raise ValueError(f"{path}: expected frame-major YM6, 1.75 MHz, 50 Hz, loop from start")
    pos = header.size + extra
    for _ in range(3):
        pos = data.index(b"\0", pos) + 1
    if len(data) != pos + 16 * count + 4 or data[-4:] != b"End!":
        raise ValueError(f"{path}: inconsistent YM6 length or trailer")
    frames = [data[i:i+16] for i in range(pos, len(data)-4, 16)]
    # No envelope, I/O, or drum data. $ff at a frame boundary is a page marker.
    if any(f[11:] != b"\0\0\xff\0\0" or max(f[8:11]) > 15 for f in frames):
        raise ValueError(f"{path}: unsupported envelope or effects")
    return frames


def bake(out):
    table = []
    for song in ("menu", "racing"):
        frames = read_ym(Path("ref") / f"{song}.ym")
        if not PAGE_FRAMES < len(frames) <= 2 * PAGE_FRAMES:
            raise ValueError(f"{song}: expected two music pages")
        for page in range(2):
            name = f"{song.upper()}{page}"
            part = frames[page*PAGE_FRAMES:(page+1)*PAGE_FRAMES]
            data = b"".join(f[:REGISTERS][::-1] for f in part) + b"\xff"
            (out / f"{name}.BIN").write_bytes(data)
            table += [f'music_{name}_name: .text "{name:<8}BIN"',
                      f'music_{name}_file: .word music_{name}_name, 0xa000, {len(data)}',
                      '    .byte 0']
    (out / "music_data.asm").write_text("\n".join(table) + "\n", encoding="ascii")
