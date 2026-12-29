"""Compile exact road changes into eight banks of executable 8080 code."""
import math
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


def transition(planes, pose, delta, old_mark, old_planes=None):
    # Relative to the new center byte, including carries across column boundaries.
    shift, old_alignment = divmod(pose // 2 + delta, 4)
    previous = (planes if old_planes is None else old_planes)[old_alignment * 2 + old_mark]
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
    # Only the narrow distant rows can move outside center columns 10..21.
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
    # HL = center, DE = slope, BC = slope increment. Shift the phase once
    # per frame so bit 3 of phase + 7 - paint rotates straight into carry.
    rows = ["    jmp project_rows", ".align 256", "directory_bias:"]
    # Add twice the old key to get the directory byte offset for this
    # alignment, paint bit and signed displacement (biased by three).
    for key in range(256):
        rows.append(f"    .byte {((key & 7) * 32 + 12 - 2 * (key & 254)) & 255}")
    rows.append("project_rows:")
    for z in range(bank * 8, bank * 8 + 8):
        key = ["    lda 0x165", f"    adi {((7 - PAINT[z]) & 15) << 4}",
               "    rlc", "    mov a, h", "    rar", "    rlc"]
        rows.append("    push h")
        if z < 40:
            rows.extend([f"    lda {0x166 + z}", "    ora a", f"    jm special_{z}",
                         "    mov l, a", *key, "    mvi h, 1", "    cmp m",
                         f"    cnz store_{z}", f"    jmp same_{z}",
                         f"special_{z}:", "    ani 63", f"    jz same_{z}",
                         "    mov l, a", *key, "    push psw", f"    call draw_{z}",
                         f"    lda {0x166 + z}", "    ani 127", "    cpi 64", f"    jc one_{z}",
                         "    sui 63", "    mov l, a", "    pop psw", f"    call draw_{z}",
                         f"    jmp same_{z}", f"one_{z}:", "    pop psw", f"    jmp same_{z}",
                         f"draw_{z}:", "    mvi h, 1", "    push psw", "    mov a, l",
                         "    adi 121", "    mov l, a", "    mov a, m", f"    cpi {z}",
                         f"    jnz morph_{z}", "    mov a, l", "    sui 121", "    mov l, a",
                         "    pop psw", "    cmp m", "    rz", f"store_{z}:"])
        else:
            rows.extend([*key, f"    lxi h, {0x115 + z}", "    cmp m", f"    jz same_{z}"])
        rows.extend(["    push b", "    push d", "    mov c, m",
                     "    mov m, a"])
        if z < 40:
            rows.extend(["    mov e, l"])
        rows.extend(["    mov l, a", "    mvi h, >directory_bias",
                     "    rrc", "    rrc", "    rrc", "    ani 31", "    mov d, a",
                     "    mov a, m", "    add c", "    add c", "    mov l, a",
                     f"    mvi h, {160 + z % 8}", "    mov c, m", "    inr l", "    mov b, m"])
        if z < 40:
            rows.extend(["    mvi a, 150", "    sub e", "    mov l, a"])
        else:
            rows.append(f"    mvi l, {129 - z}")
        rows.extend(["    call 0x111", "    pop d", "    pop b"])
        if z < 40:
            rows.extend(["    ret", f"morph_{z}:", f"    mvi m, {z}", f"    jc deeper_{z}",
                         "    pop psw", "    push b", f"    mvi b, {z + 128}", "    jmp 0x1b6",
                         f"deeper_{z}:", "    pop psw", "    push b", f"    mvi b, {z}", "    jmp 0x1b6"])
        rows.extend([f"same_{z}:", "    pop h", "    dad d", "    xchg", "    dad b", "    xchg"])
    return [".org 0xa000", *("    .word " + tails.get(seq, "0") for seq in entries),
            *rows, "    ret", *code]


def cars():
    with Image.open(SRC.parent / "ref" / "Pixel Art Sports Car Turning Sprite Sheet.png") as sheet:
        straight, left, sharp = (coupe(sheet, i).crop((0, 0, 40, 22)) for i in range(3))
    hero = [straight, left, left.transpose(Image.Transpose.FLIP_LEFT_RIGHT)]
    traffic = [straight.resize(size, Image.Resampling.NEAREST)
               for size in ((8, 6), (16, 10), (24, 16), (32, 22))]
    for i, image in enumerate(hero + traffic + [sharp, sharp.transpose(Image.Transpose.FLIP_LEFT_RIGHT)]):
        body = 1 if 3 <= i < 7 else 2
        colors = [3, 3, body, 3, 2, 3, 1, 1, 1, 1, 1, 1, 1, body, 1, 2, 0]
        yield image.point(colors + [0] * (256 - len(colors)))


DEPTHS = [*range(4, 20), 21, *range(24, 43, 2), 45, 48, 51, 54, 57]


def car_code(shift=0):
    # Byte-aligned traffic is drawn first. Masked player pixels go on top.
    sprites = list(cars())
    # Traffic emerges roof first: clip the bottom, not the top of the car.
    partial = [car.crop((0, 0, car.width, h)) for car in sprites[3:5] for h in range(1, car.height)]
    frames = sprites[:7] + sprites[3:7] + partial + sprites[7:] + sprites[7:]
    code = [".org 0xe000" if shift else ".org 0x8000",
            "    .word " + ", ".join(f"car_{i}" if not shift or i < 3 or i >= 25 else "0"
                                     for i in range(len(frames)))]
    for index, sprite in enumerate(frames):
        if shift and 3 <= index < 25:
            continue
        code.append(f"car_{index}:")
        if index >= 27:
            # Steady steering moves 2 or 4 pixels. Overwrite the union of
            # both footprints in one pass when no traffic is underneath.
            start = shift
            if index == 28 and shift < 4:
                code.append("    dcr h")
                start += 8
            width = (start + 40 + (4 if index == 27 else 0) + 7) & ~7
            padded = Image.new("L", (width, sprite.height))
            padded.paste(sprite, (start, 0))
            sprite = padded
        elif shift:
            padded = Image.new("L", (48, sprite.height))
            padded.paste(sprite, (shift, 0))
            sprite = padded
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
                    elif (index < 3 or index in (25, 26)) and mask:
                        if mask != 255:
                            code.extend(["    mov a, m", f"    ani {mask}"])
                            if value:
                                code.append(f"    ori {value}")
                            code.append("    mov m, a")
                    elif value == 255:
                        code.append("    mov m, c")
                    else:
                        code.append(f"    mvi m, {value}" if value else "    mov m, b")
                    if y:
                        code.append("    inr l")
                if index in (7, 8):
                    code.append(f"clipped_{index}_{plane}_{x}:")
        code.append("    ret")
    return code


def skyline():
    with Image.open(SRC / "skyline.png") as source:
        colors = source.crop((0, 6, 256, 126))
        density = (4, 0, 2, 3, 0, 0, 16, 0, 8, 12, 0, 16, 16, 0, 0, 0)
        sky = colors.point(list(density) + [0] * 240, "L")
        sky = sky.resize((256, 36), Image.Resampling.BOX)
    image = Image.new("1", sky.size)
    # Keep sky solid and clouds white. Dither only the architecture.
    bayer = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
    for y in range(36):
        for x in range(256):
            threshold = 4 if y < 18 else bayer[y % 4][x % 4]
            image.putpixel((x, y), sky.getpixel((x, y)) > threshold)
    return image


def profile(t):
    # The ridge replaces distant samples with nearer ones. Past the
    # summit, stretch the distant road into a valley before leveling off.
    depths = []
    for y in range(40):
        crest = max(0, (48 - abs(t - 48) - 2 * y) // 4)
        valley = max(0, (28 - abs(t - 100) - abs(20 - y) * 3 // 2) // 4)
        depths.append(y + crest - valley)
    return depths


def profiles(early):
    data = bytearray()
    for t in range(128):
        # Bend changes happen on whole steps. Offset the more expensive
        # depth changes by half a step so they don't hit the same frame.
        step = (t - early) % 128
        depths = profile(step)
        previous = profile((step - 1) % 128)
        assert max(abs(a - b) for a, b in zip(depths, previous)) <= 1
        record = bytearray(64)
        # Bit 7 selects the slow path for skipped, repeated or remapped
        # samples. Bit 6 draws twice; the low bits address previous[y].
        record[:40] = bytes([128]) * 40
        for y, z in enumerate(depths):
            assert depths.count(z) <= 2
            if record[z] != 128:
                record[z] |= 192
            else:
                record[z] = 21 + y + (128 if previous[y] != z else 0)
        # A moving vanishing point gives turns a heading as well as a bend.
        # The linear term fades to zero at the fixed dashboard edge.
        phase = 2 * t + 1 - early
        sweep = min(phase % 128, 128 - phase % 128)
        # Add one pixel of heading when curvature changes to offset the
        # two-pixel movement it otherwise induces around the middle rows.
        heading = min(60, sweep + (sweep + 2) // 5) * (1 if phase < 128 else -1)
        bend = -round(heading / 6)
        drop = round(11 * (1 - math.cos(math.pi * min(t, 96) / 48)))
        z = DEPTHS[(t + 17) % 32]
        z -= round(drop * max(0, z - 20) / 37)
        y = next((i for i, depth in enumerate(depths) if depth >= z), z)
        if z < depths[0]:
            y = 2 * (z - depths[0])
        assert y + 6 <= 64 - drop
        curve = (128 + heading) * 256 + bend * z * (65 - z) // 2
        struct.pack_into("<bBBBBbH", record, 40, -drop, 130, 124 - y,
                         z, heading & 255, bend, curve)
        data.extend(record)
    return data


def morph_sequences(road, bank, shift):
    for i in range(64):
        z, pose = divmod(i, 8)
        z += bank * 8
        if 0 <= z + shift < 40:
            yield i, [transition(road[z], pose, k // 2 - 2, k & 1, road[z + shift])
                      for k in range(10)]


def morph_bank(sequences, shift, addresses):
    # Each list is a stack of calls. Bit 15 terminates the last address.
    base = 0x8000 if shift == -1 else 0xe000
    data = bytearray(128 + 64 * 20)
    lists = {}
    for i, entries in sequences:
        struct.pack_into("<H", data, i * 2, base + 128 + i * 20)
        for k, seq in enumerate(entries):
            assert seq, "a depth change must write at least one byte"
            if seq not in lists:
                lists[seq] = base + len(data)
                for j, piece in enumerate(seq):
                    end = 0x8000 if j == len(seq) - 1 else 0
                    data.extend(struct.pack("<H", addresses[piece] | end))
            struct.pack_into("<H", data, 128 + i * 20 + k * 2, lists[seq])
    return data


def bake():
    OUT.mkdir(exist_ok=True)
    rows = list(road_rows())
    banks = [[] for _ in range(8)]
    init = ["initial_road:", "    mvi c, 255"]
    pieces = {}
    road = []
    for z in range(64):
        planes = []
        for pose in range(8):
            row = rows[z * 8 + pose // 2 + (pose & 1) * 4]
            planes.append([bytes(sum(128 >> i for i in range(8) if row.getpixel((x + i, 0)) & bit)
                                 for x in range(0, 512, 8)) for bit in (8, 4)])
        road.append(planes)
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
    morphs = {(bank, shift): list(morph_sequences(road, bank, shift))
              for bank in range(5) for shift in (-1, 1)}
    for sequences in morphs.values():
        for _, entries in sequences:
            for seq in entries:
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
    init.append("    ret")
    for count in range(32, 0, -1):
        init.extend([f"fill_{count}:", "    mov m, c", "    inr h"])
    initial = assemble("INITIAL", [".org 0xd480", *init, "    ret"])
    table = ['drivers_name: .text "DRIVERS BIN"',
             f"drivers_load: .word drivers_name, 0x8000, {len(actors) + len(actors) % 2}",
             "    .byte 0"]
    for bank, entries in enumerate(banks):
        name = f"PATCH{bank}"
        data = assemble(name, bank_code(entries, addresses, bank))
        if bank == 0:
            # Column-major, bottom first, for the startup copy from $D000.
            pixels = skyline().tobytes()
            data += bytes(0x3000 - len(data))
            data += b"".join(pixels[x::32][::-1] for x in range(32))
            data += initial
        if len(data) > 16384:
            raise ValueError(f"{name} exceeds executable window: {len(data)}")
        (OUT / (name + ".BIN")).write_bytes(data + bytes(len(data) % 2))
        table.extend([f'file_{bank}: .text "{name}  BIN"',
                      f"load_{bank}: .word file_{bank}, 0xa000, {len(data) + len(data) % 2}",
                      "    .byte 0"])
    table.extend([".align 4096", f'stores: .incbin "{OUT.as_posix()}/STORES.BIN"',
                  ".if stores != 0x2000", '    .error "transition target base moved"', ".endif"])
    extras = [(bank, shift, morph_bank(sequences, shift, addresses))
              for (bank, shift), sequences in morphs.items()]
    extras.extend([(6, -1, profiles(True)), (7, -1, profiles(False))])
    for shift in (2, 4, 6):
        data = assemble(f"SHIFT{shift}", car_code(shift))
        extras.append((4 + shift // 2, 1, data + bytes(len(data) % 2)))
    for i, (bank, shift, data) in enumerate(extras):
        if len(data) > 8192:
            raise ValueError((bank, shift, len(data)))
        name = f"HILL{i}" if i < 12 else f"SHIFT{2 * (i - 11)}"
        (OUT / f"{name}.BIN").write_bytes(data)
        window = 64 if shift == -1 else 128
        table.extend([f'hill_name_{i}: .text "{name:<8}BIN"',
                      f"hill_load_{i}: .word hill_name_{i}, {0x8000 if shift == -1 else 0xe000}, {len(data)}",
                      f"    .byte 0, {window + bank % 4}, {bank // 4}"])
    positions = [108 - 2 * round(54 * offset / 40) for offset in range(-40, 41)]
    table.append("player_positions: .byte " + ", ".join(map(str, positions)))
    (OUT / "scanlines.asm").write_text("\n".join(table) + "\n", encoding="ascii")


if __name__ == "__main__":
    bake()
