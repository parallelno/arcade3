"""Build Vector planes, compiled sprites and a register-stream AY song."""
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from race import COLORS, PAINT, artwork, gates, road_rows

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


def write_pixel(mask, byte):
    if not mask:
        return [{0: "    mov m, b", 255: "    mov m, c"}.get(byte, f"    mvi m, {byte}")]
    if mask == 255:
        return []
    return ["    mov a, m", f"    ani {mask}"] + ([f"    ori {byte}"] if byte else []) + ["    mov m, a"]


def sprite_bank(name, images, bank):
    """Assemble relocatable, straight-line draws for the active pose caches."""
    labels = [f"frame_{i}" for i in range(len(images) + 1)]
    code = [".word " + ", ".join(labels)]
    for label, image in zip(labels, images):
        code.extend([".align 32", label + ":"])
        mask = image.point(lambda p: 15 if p == 16 else 0)
        data = list(zip(planes(mask), planes(image)))
        width = image.width // 8
        for j in range(4 * width):
            if j:
                code.append("    mov l, d")
                if j % width:
                    code.append("    inr h")
                else:
                    code.extend(["    mov a, h", f"    adi {33 - width}", "    mov h, a"])
            column = data[j * image.height:(j + 1) * image.height]
            while column and column[-1][0] == 255:
                column.pop()
            for i, pixel in enumerate(column):
                if i:
                    code.append("    inr l")
                code.extend(write_pixel(*pixel))
        code.append("    ret")
    code.extend([".align 32", labels[-1] + ":", ".word 0"])
    asm, binary = OUT / (name + ".asm"), OUT / (name + ".BIN")
    asm.write_text("\n".join(code) + "\n", encoding="ascii")
    subprocess.run([Path("tools/local/v6asm/target/release/v6asm.exe"), asm, "-o", binary], check=True)
    data = binary.read_bytes()
    offsets = struct.unpack_from(f"<{len(labels)}H", data)
    if len(data) > 32768 or offsets[-1] != len(data) - 2:
        raise ValueError(f"{name} exceeds the sprite bank or has an invalid directory")
    entries = []
    for image, start, end in zip(images, offsets, offsets[1:]):
        limit = 768 if image.height == 8 else 2048
        if start % 32 or not 0 < end - start <= limit:
            raise ValueError(f"{name}: invalid sprite cache span {start}..{end}")
        entries.append(f"    .word {32768 + start}\n    .byte {(end - start) // 32}, RAM_DISK_S{bank}")
    return entries


def bake_sprites(images):
    """Generate masked writes and share identical column tails to fit below the stack."""
    code = ["sprite_table: .word " + ", ".join(f"pose_{i}" for i in range(len(images)))]
    routines = {}
    for i, image in enumerate(images):
        assert image.width % 8 == 0
        width = image.width // 8
        code.append(f"pose_{i}:")
        mask = image.point(lambda p: 15 if p == 16 else 0)
        data = list(zip(planes(mask), planes(image)))
        for j in range(4 * width):
            column = data[j * image.height:(j + 1) * image.height]
            while column and column[-1][0] == 255:
                column.pop()
            label = routines.setdefault(tuple(column), f"column_{len(routines)}")
            if j == 4 * width - 1:
                code.append(f"    jmp {label}")
                break
            code.extend([f"    call {label}", "    mov l, d"])
            if (j + 1) % width:
                code.append("    inr h")
            else:
                code.extend(["    mov a, h", f"    adi {33 - width}", "    mov h, a"])
    tails = {}
    for column in sorted(routines, key=len, reverse=True):
        label = routines[column]
        code.append(f"{label}:")
        for i, (mask, byte) in enumerate(column):
            suffix = column[i:]
            if suffix in tails:
                code.append(f"    jmp {tails[suffix]}")
                break
            tails[suffix] = f"{label}_row_{i}"
            code.append(tails[suffix] + ":")
            code.extend(write_pixel(mask, byte))
            if i + 1 < len(column):
                code.append("    inr l")
        else:
            code.append("    ret")
    return code


def graphics():
    field, groups = artwork()
    save("FIELD", bytes(planes(field)))
    road = b"".join(bytes(planes(row, (8, 4))) for row in road_rows())
    save("ROAD", road[:32768])
    save("MID", road[32768:49152])
    save("NEAR", road[49152:])
    header, images = ["const u8 paint[] = {" + ", ".join(map(str, PAINT)) + "};"], []
    actor_count = 0
    code = ["actor_table:"]
    for bank, name, keys in [(0, "CARS", ("CAR",)),
                             (1, "SCENE", ("TRAFFIC", "SCENERY", "BURST", "DUST")),
                             (2, "STREET", ("STREET",))]:
        frames = []
        for key in keys:
            header.append(f"#define {key} {actor_count}")
            frames.extend(groups[key])
            actor_count += len(groups[key])
        code.extend(sprite_bank(name, frames, bank))
    code.append("gate_table:")
    panels = bytearray()
    for frame in gates(field):
        code.append(f"    .word {32768 + len(panels)}")
        panels.extend(planes(frame))
    save("GATES", panels)
    for name in ("DIGIT", "GEAR", "BAR", "NOTICE", "RESTART"):
        header.append(f"#define {name} {len(images)}")
        images.extend(groups[name])
    code.extend(bake_sprites(images))
    code.append(f"FLAME_ALT = {len(groups['CAR']) // 3 * 2}")
    palette = [round(r / 255 * 7) | round(g / 255 * 7) << 3 | round(b / 255 * 3) << 6
               for r, g, b in COLORS]
    code.append("game_palette: .byte " + ", ".join(map(str, palette)))
    # The stack copier transfers pairs of rows. Round the traffic band outwards.
    depths = [t if t < 16 else 16 + 3 * (t - 16) for t in range(32)]
    sizes = [sum(z >= limit for limit in (10, 24, 40)) for z in depths]
    first, end = [], []
    for t, (z, size) in enumerate(zip(depths, sizes)):
        y = 124 - z
        height = groups["TRAFFIC"][size].height
        first.append(y & ~1 if 0 < t < 30 else 0)
        end.append((y + height + 1) & ~1 if 0 < t < 30 else 0)
    for key, values in (("depth_z", depths), ("depth_size", sizes),
                        ("band_first", first), ("band_end", end)):
        header.append(f"static const u8 {key}[] = {{" + ", ".join(map(str, values)) + "};")
    (OUT / "sprites.h").write_text("\n".join(header) + "\n", encoding="ascii")
    (OUT / "sprites.asm").write_text("\n".join(code) + "\n", encoding="ascii")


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


if __name__ == "__main__":
    graphics()
    music()
