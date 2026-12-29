"""Compile exact road changes into eight banks of executable 8080 code."""
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from PIL import Image
from race import PAINT, SRC, coupe, road_rows

AUDIT = "--audit" in sys.argv
OUT = Path("build/audit" if AUDIT else "build")
ASM = Path("tools/local/v6asm/target/release/v6asm.exe")


def assemble(name, lines):
    source = OUT / (name + ".asm")
    binary = OUT / (name + ".BIN")
    source.write_text("\n".join(lines) + "\n", encoding="ascii")
    subprocess.run([ASM, source, "-o", binary], check=True)
    return binary.read_bytes()


def transition(planes, pose, delta, old_mark):
    # Relative to the new center byte, including carries across column boundaries.
    shift, old_alignment = divmod(pose // 2 + delta, 4)
    previous = planes[old_alignment * 2 + old_mark]
    changes = []
    for plane, pixels in enumerate(planes[pose]):
        for x, value in enumerate(pixels):
            old = x - shift
            if value != (previous[plane][old] if 0 <= old < 64 else 0):
                column = x + 96 * plane
                if changes and len(changes[-1]) == 2 and changes[-1][0] == column - 1:
                    changes[-1] += (value,)
                else:
                    changes.append((column, value))
    return tuple(changes)


def store_code(piece):
    # D is the center column (10..21). L stays on the same scanline.
    column, *values = piece
    code = ["    mov a, d", f"    adi {96 + column}", "    mov h, a"]
    for i, value in enumerate(values):
        if i:
            code.append("    inr h")
        x = (column + i) % 96
        if x < 22 or x >= 43:
            if i:
                code.append("    mov a, h")
            if column >= 96:
                code.append("    cpi 224")
                outside = "c"
            elif x < 22:
                code.append("    cpi 128")
                outside = "c"
            else:
                code.append("    cpi 160")
                outside = "nc"
            if i + 1 == len(values):
                code.append("    r" + outside)
            else:
                code.append(f"    j{outside} @second")
        code.append(f"    mvi m, {value}")
        if AUDIT:
            code.append("    inr c")
        if not i and len(values) == 2:
            code.append("@second:")
    return code + ["    ret"]


def bank_code(entries, addresses, bank):
    # Reuse common endings by jumping into already emitted call sequences.
    code, tails = [], {}
    for sequence in sorted(set(entries) - {()}, key=lambda seq: (-len(seq), seq)):
        for i, piece in enumerate(sequence):
            tail = sequence[i:]
            if tail in tails:
                if i:
                    code.append("    jmp " + tails[tail])
                break
            label = f"t{len(tails)}"
            tails[tail] = label
            op = "jmp" if len(tail) == 1 else "call"
            code.extend([label + ":", f"    {op} {addresses[piece]}"])
    # HL = center, DE = slope, BC = slope increment. The phase subtraction
    # is reversed so bit 3 of phase + 7 - paint is the desired marking bit.
    rows = ["    jmp project_rows", ".align 256", "directory_bias:"]
    # Add twice the old key to get the directory byte offset for this
    # alignment, paint bit and signed displacement (biased by three).
    for key in range(256):
        rows.append(f"    .byte {((key & 7) * 32 + 12 - 2 * (key & 254)) & 255}")
    rows.append("project_rows:")
    for z in range(bank * 8, bank * 8 + 8):
        rows.extend(["    lda 0x114", f"    adi {(7 - PAINT[z]) & 255}",
                     "    rrc", "    rrc", "    rrc", "    rrc", "    mov a, h", "    rar",
                     "    rlc", "    push h", f"    lxi h, {0x115 + z}", "    cmp m",
                     f"    jz same_{z}", "    push b", "    push d", "    mov c, m",
                     "    mov m, a", "    mov l, a", "    mvi h, >directory_bias",
                     "    rrc", "    rrc", "    rrc", "    ani 31", "    mov d, a",
                     "    mov a, m", "    add c", "    add c", "    mov l, a",
                     f"    mvi h, {160 + z % 8}", "    mov c, m", "    inr l", "    mov b, m",
                     f"    mvi l, {129 - z}", "    call 0x111", "    pop d", "    pop b",
                     f"same_{z}:", "    pop h", "    dad d", "    xchg", "    dad b", "    xchg"])
    return [".org 0xa000", *("    .word " + tails.get(seq, "0") for seq in entries),
            *rows, "    ret", *code]


def cars():
    with Image.open(SRC.parent / "ref" / "Pixel Art Sports Car Turning Sprite Sheet.png") as sheet:
        straight, left = (coupe(sheet, i).crop((0, 0, 40, 22)) for i in (0, 1))
    hero = [straight, left, left.transpose(Image.Transpose.FLIP_LEFT_RIGHT)]
    traffic = [straight.resize(size, Image.Resampling.NEAREST)
               for size in ((8, 6), (16, 10), (24, 16), (32, 22))]
    for i, image in enumerate(hero + traffic):
        body = 2 if i < 3 else 1
        colors = [3, 3, body, 3, 2, 3, 1, 1, 1, 1, 1, 1, 1, body, 1, 2, 0]
        yield image.point(colors + [0] * (256 - len(colors)))


def car_code():
    # Byte-aligned traffic is drawn first. Masked player pixels go on top.
    sprites = list(cars())
    # Traffic emerges roof first: clip the bottom, not the top of the car.
    partial = [car.crop((0, 0, car.width, h)) for car in sprites[3:5] for h in range(1, car.height)]
    frames = sprites + sprites[3:] + partial
    code = [".org 0x8000", "    .word " + ", ".join(f"car_{i}" for i in range(len(frames)))]
    depths = [*range(4, 20), 21, *range(24, 43, 2), 45, 48, 51, 54, 57]
    code.extend([".align 64", "    .byte " + ", ".join(map(str, depths)), ".align 256"])
    for bend in range(-4, 5):
        code.append("    .word " + ", ".join(str(0x8000 + bend * z * (65 - z) // 2)
                                            for z in depths))
    for index, sprite in enumerate(frames):
        code.append(f"car_{index}:")
        for plane, bit in enumerate((2, 1)):
            if plane:
                code.extend(["    mov a, h", f"    adi {33 - sprite.width // 8}", "    mov h, a"])
            for x in range(0, sprite.width, 8):
                if x:
                    code.append("    inr h")
                code.append("    mov l, d")
                for y in reversed(range(sprite.height)):
                    # Clip the old footprint to the previously visible road.
                    if index in (7, 8):
                        code.extend(["    mov a, l", "    cmp e", f"    jnc clipped_{index}_{plane}_{x}"])
                    pixels = [sprite.getpixel((x + j, y)) for j in range(8)]
                    mask = sum(128 >> j for j, p in enumerate(pixels) if not p)
                    value = sum(128 >> j for j, p in enumerate(pixels) if p & bit)
                    if 7 <= index < 11:
                        code.append("    mov m, b")
                    elif index < 3 and mask:
                        if mask != 255:
                            code.extend(["    mov a, m", f"    ani {mask}"])
                            if value:
                                code.append(f"    ori {value}")
                            code.append("    mov m, a")
                    else:
                        code.append(f"    mvi m, {value}" if value else "    mov m, b")
                    if y:
                        code.append("    inr l")
                if index in (7, 8):
                    code.append(f"clipped_{index}_{plane}_{x}:")
        code.append("    ret")
    return code


def bake():
    OUT.mkdir(exist_ok=True)
    rows = list(road_rows())
    banks = [[] for _ in range(8)]
    init = ["initial_road:", "    mvi c, 255"]
    pieces = {}
    for z in range(64):
        planes = []
        for pose in range(8):
            row = rows[z * 8 + pose // 2 + (pose & 1) * 4]
            planes.append([bytes(sum(128 >> i for i in range(8) if row.getpixel((x + i, 0)) & bit)
                                 for x in range(0, 512, 8)) for bit in (8, 4)])
        for plane, pixels in enumerate(planes[0]):
            if not plane:
                full = [x for x, v in enumerate(pixels[16:48]) if v == 255]
                init.extend([f"    lxi h, {(128 + full[0]) * 256 + 129 - z}",
                             f"    call fill_{len(full)}"])
            for x, value in enumerate(pixels[16:48]):
                if value and (plane or value != 255):
                    init.extend([f"    lxi h, {(128 + 96 * plane + x) * 256 + 129 - z}",
                                 f"    mvi m, {value}"])
        for pose in range(8):
            # Six pixels either way covers four pixels of steering plus bending.
            for index in range(16):
                seq = transition(planes, pose, index // 2 - 3, index & 1) if index < 14 else ()
                banks[z // 8].append(seq)
                for piece in seq:
                    pieces.setdefault(piece, f"store_{len(pieces)}")
    code = [".org 0x2000"]
    for piece, name in pieces.items():
        code.extend([name + ":", *store_code(piece)])
    # Ask the assembler for the addresses rather than duplicating instruction sizes.
    code.extend(f"    .word {name}" for name in pieces.values())
    raw = assemble("STORES", code)
    end = len(raw) - 2 * len(pieces)
    addresses = dict(zip(pieces, struct.unpack_from(f"<{len(pieces)}H", raw, end)))
    (OUT / "STORES.BIN").write_bytes(raw[:end])
    actors = assemble("DRIVERS", car_code())
    if len(actors) > 8192:
        raise ValueError("Car code exceeds $8000..$9fff")
    (OUT / "DRIVERS.BIN").write_bytes(actors + bytes(len(actors) % 2))
    # Index the profile by whole distance units, independent of render rate.
    hill = []
    for t in range(128):
        rise = min(5, t // 6) if t < 36 else max(-5, 5 - (t - 36) // 3)
        if t >= 80:
            rise = min(0, -5 + (t - 80) // 6)
        hidden = max(0, min(14, t - 30, 66 - t))
        hill.extend((rise, 130 - hidden))
    table = ["hill: .byte " + ", ".join(map(str, hill)),
             'drivers_name: .text "DRIVERS BIN"',
             f"drivers_load: .word drivers_name, 0x8000, {len(actors) + len(actors) % 2}",
             "    .byte 0"]
    for bank, entries in enumerate(banks):
        name = f"PATCH{bank}"
        data = assemble(name, bank_code(entries, addresses, bank))
        if len(data) > 16384:
            raise ValueError(f"{name} exceeds executable window: {len(data)}")
        (OUT / (name + ".BIN")).write_bytes(data + bytes(len(data) % 2))
        table.extend([f'file_{bank}: .text "{name}  BIN"',
                      f"load_{bank}: .word file_{bank}, 0xa000, {len(data) + len(data) % 2}",
                      "    .byte 0"])
    init.append("    ret")
    for count in range(32, 0, -1):
        init.extend([f"fill_{count}:", "    mov m, c", "    inr h"])
    table.extend([".align 4096", f'stores: .incbin "{OUT.as_posix()}/STORES.BIN"',
                  ".if stores != 0x2000", '    .error "transition target base moved"', ".endif",
                  *init, "    ret"])
    (OUT / "scanlines.asm").write_text("\n".join(table) + "\n", encoding="ascii")


if __name__ == "__main__":
    bake()
