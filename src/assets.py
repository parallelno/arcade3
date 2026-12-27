"""Build Vector planes, masked stack sprites and a register-stream AY song."""
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from race import COLORS, artwork, road_rows

OUT = Path("build")


def planes(image, bits=(8, 4, 2, 1)):
    pixels = image.load()
    for bit in bits:
        for x in range(0, image.width, 8):
            for y in reversed(range(image.height)):
                yield sum(128 >> i for i in range(8) if pixels[x + i, y] & bit)


def save(name, data):
    if len(data) > 32768:
        raise ValueError(f"{name}: RAM disk overflow ({len(data)} bytes)")
    (OUT / (name + ".BIN")).write_bytes(data + bytes(len(data) % 2))


def graphics():
    field, groups = artwork()
    save("FIELD", bytes(planes(field)))
    road = b"".join(bytes(planes(row, (8, 4))) for row in road_rows())
    save("ROAD", road[:32768])
    save("MID", road[32768:49152])
    save("NEAR", road[49152:])
    actors = bytearray()
    header, table, code = [], [], []
    columns = {}
    for name, images in groups.items():
        header.append(f"#define {name} {len(table)}")
        for image in images:
            assert image.width % 8 == 0
            shape = f"shape_{len(table)}"
            table.append(f"    .word {0x8000 + len(actors)}, {shape}")
            mask = bytes(planes(image.point(lambda p: 15 if p == 16 else 0)))
            for m, bits in zip(mask, planes(image)):
                if m != 255:
                    actors.extend((m, bits))
            pattern = []
            width = image.width // 8
            for i in range(width):
                part = mask[i * image.height:(i + 1) * image.height]
                kind = bytes(min(m, 1) if m != 255 else 255 for m in part)
                pattern.append(columns.setdefault(kind, f"col_{len(columns)}"))
            sequence = (pattern + [f"plane_{width}"]) * 3 + pattern + ["finish_blit"]
            code.append(f"{shape}: .word " + ", ".join(sequence))
    for width in range(1, 6):
        code.extend([f"plane_{width}:", "    mov a, h", f"    adi {32 - width}",
                     "    mov h, a", "    jmp dispatch"])
    for mask, name in columns.items():
        code.append(name + ":")
        active = mask.rstrip(b"\xff")
        first = len(active) - len(active.lstrip(b"\xff"))
        for i, m in enumerate(active):
            if m != 255:
                if i == first:
                    code.append("    ei")
                code.append("    pop b")
                if m:
                    code.extend(["    mov a, m", "    ana c", "    ora b", "    mov m, a"])
                else:
                    code.append("    mov m, b")
            code.append("    inr l")
        if active:
            code.extend(["    mov a, l", f"    sui {len(active)}", "    mov l, a"])
        code.extend(["    inr h", "    jmp dispatch"])
    actors.extend(round(r / 255 * 7) | round(g / 255 * 7) << 3 | round(b / 255 * 3) << 6
                  for r, g, b in COLORS)
    save("ACTORS", actors)
    (OUT / "sprites.h").write_text("\n".join(header) + "\n", encoding="ascii")
    (OUT / "sprites.asm").write_text("\n".join(["sprite_table:", *table, *code]) + "\n",
                                     encoding="ascii")


def music():
    regs = [bytearray(512) for _ in range(14)]
    regs[7][:] = bytes([0x38]) * 512
    regs[13][:] = bytes([255]) * 512
    for step in range(64):
        root = (45, 45, 41, 43, 45, 48, 43, 40)[step // 8]
        lead = root + (19, 24, 26, 19, 31, 26, 24, 14, 19, 22, 24, 31, 29, 26, 19, 17)[step % 16]
        for channel, note in enumerate((lead, root + 12 * (step % 2), root + 7)):
            period = round(1750000 / (16 * 440 * 2 ** ((note - 69) / 12)))
            for t in range(8):
                i = step * 8 + t
                regs[2 * channel][i] = period & 255
                regs[2 * channel + 1][i] = period >> 8
                regs[8 + channel][i] = max(0, (10, 10, 7)[channel] - t)
    (OUT / "MUSIC.raw").write_bytes(b"".join(regs))
    song = bytearray(28)
    with TemporaryDirectory() as folder:
        raw = Path(folder) / "reg"
        target = Path(folder) / "reg.zx0"
        for i, stream in enumerate(regs):
            raw.write_bytes(stream)
            struct.pack_into("<H", song, 2 * i, 0x8EE0 + len(song))
            subprocess.run([Path("tools/local/zx0/salvador.exe"), "-classic", "-w", "256",
                            raw, target], check=True, stdout=subprocess.DEVNULL)
            song.extend(target.read_bytes())
            target.unlink()
    save("MUSIC", song)


graphics()
music()
