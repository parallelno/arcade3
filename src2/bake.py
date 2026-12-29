"""Compile exact road changes into eight banks of executable 8080 code."""
import math
import struct
import subprocess
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from PIL import Image, ImageChops, ImageDraw
from race import ATLAS, PAINT, SRC, coupe, cutout, explosions, roadside, street, text

AUDIT = "--audit" in sys.argv
OUT = Path("build/audit" if AUDIT else "build")
ASM = Path("tools/local/v6asm/target/release/v6asm.exe")


def lanes(t, y):
    # The start of each merge travels from the horizon to the foreground.
    return (4, 3, 2, 3)[((t - 16 - y // 4) % 128) // 32]


def lane_width(z):
    return round((12 + 2*z) * 0.6)


def road_rows(count):
    # Two through lanes straddle the projection center. The third lane
    # opens on the right and the fourth on the left, without moving them.
    first = -2 if count == 4 else -1
    for z in range(64):
        pitch = lane_width(z)
        edge = 1 + z // 5
        width = 1 + z // 11
        for marked in (False, True):
            for shift in range(0, 8, 2):
                mid = 256 + shift
                row = Image.new("L", (512, 1))
                left = mid + first * pitch
                right = left + count * pitch
                row.paste(4 if marked else 12, (left-edge, 0, right+edge, 1))
                row.paste(8, (left, 0, right, 1))
                if marked:
                    for i in range(1, count):
                        x = left + i*pitch - width // 2
                        row.paste(12, (x, 0, x+width, 1))
                yield row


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
    # Rows near the screen edges need column clipping.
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
    # Stores in a row have disjoint destinations. Factor frequent pairs
    # into shared subroutines even when the stores were not adjacent.
    code, targets = [], dict(addresses)
    sequences = dict.fromkeys(entries)
    chains = list(sequences)
    while True:
        counts = Counter(pair for s in chains for pair in combinations(s, 2))
        pair, uses = counts.most_common(1)[0]
        if uses < 3:
            pair = next((s for s in chains if len(s) == 2 and counts[s] == 2), None)
            if pair is None:
                break
        token = len(code)
        targets[token] = f"pair{token}"
        a, b = pair
        code.extend([f"pair{token}:", f"    call {targets[a]}", f"    jmp {targets[b]}"])
        chains = [(token,) + tuple(p for p in s if p not in pair) if a in s and b in s else s
                  for s in chains]
    # Use the gap before the page-aligned bias table for 42 call/jump pairs.
    prefix, code = code[:126], code[126:]
    labels = {(): "no_changes"}
    code.append("no_changes: ret")
    for i, (seq, chain) in enumerate(zip(sequences, chains)):
        if len(chain) == 1:
            labels[seq] = str(targets[chain[0]])
        elif chain:
            labels[seq] = f"t{i}"
            code.append(f"t{i}:")
            code.extend(f"    call {targets[p]}" for p in chain[:-1])
            code.append(f"    jmp {targets[chain[-1]]}")
    # HL = center, DE = slope, BC = slope increment. Shift the phase once
    # per frame so bit 3 of phase + 7 - paint rotates straight into carry.
    rows = ["    jmp project_rows", *prefix, ".align 256", "directory_bias:"]
    # Add twice the old key to get the directory byte offset for this
    # alignment, paint bit and signed displacement (biased by one).
    for key in range(256):
        rows.append(f"    .byte {((key & 7) * 12 + 4 - 2 * (key & 254)) & 255}")
    rows.append("project_rows:")
    main, helpers = rows, []
    for z in range(bank * 8, bank * 8 + 8):
        key = ["    lda 0x165", f"    adi {((7 - PAINT[z]) & 15) << 4}",
               "    rlc", "    mov a, h", "    rar", "    rlc"]
        # Keep the unchanged-depth path inline; only branch out for stores
        # and projected rows that repeat or skip a depth.
        rows.append("    push h")
        if z < 40:
            rows.extend([f"    lda {0x166 + z}", "    ora a", f"    jm special_{z}",
                         "    mov l, a", *key, "    mvi h, 1", "    cmp m",
                         f"    cnz store_{z}"])
            rows = helpers
            rows.extend([f"special_{z}:", "    ani 63", f"    jz same_{z}",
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
                     "    mov m, a", "    inr h", "    mov b, m", "    inr c", "    dcr c",
                     f"    jz refresh_{z}"])
        if z < 40:
            rows.extend(["    mov e, l"])
        rows.extend(["    mov l, a", "    mvi h, >directory_bias",
                     "    rrc", "    rrc", "    rrc", "    ani 31", "    mov d, a",
                     "    mov a, m", "    add c", "    add c", "    add b",
                     f"    mvi h, {160 + z % 8}", f"    jnc base_{z}", "    inr h", f"base_{z}:",
                     f"    adi {32*(z%8)}", f"    jnc page_{z}", "    inr h", f"page_{z}:",
                     "    mov l, a", "    mov c, m", "    inr l", "    mov b, m"])
        if z < 40:
            rows.extend(["    mvi a, 150", "    sub e", "    mov l, a"])
        else:
            rows.append(f"    mvi l, {129 - z}")
        rows.extend(["    call 0x111", "    pop d", "    pop b"])
        if z < 40:
            rows.extend(["    ret", f"morph_{z}:", f"    mvi m, {z}", "    mov a, l",
                         "    sui 121", "    mov l, a", "    pop psw", "    push b", "    push d",
                         "    mov m, a", "    inr h", "    mov b, m"])
        else:
            rows.append(f"    jmp same_{z}")
        rows.extend([f"refresh_{z}:", f"    mvi c, {z}", "    call 0x1b6", "    pop d", "    pop b",
                     "    ret" if z < 40 else f"    jmp same_{z}"])
        rows = main
        rows.extend([f"same_{z}:", "    pop h", "    dad d", "    xchg", "    dad b", "    xchg"])
    return [".org 0xa000", *("    .word " + labels[seq] for seq in entries),
            *rows, "    ret", *helpers, *code]


def cars():
    with Image.open(SRC.parent / "ref" / "Pixel Art Sports Car Turning Sprite Sheet.png") as sheet:
        straight, left, sharp = (coupe(sheet, i).crop((0, 0, 40, 22)) for i in range(3))
    # Preserve the tail-light housings, diffuser and glass highlights at
    # the final pixel size instead of losing them to palette reduction.
    for image, center, radius in ((straight, 20, 16), (left, 24, 14), (sharp, 27, 11)):
        pen = ImageDraw.Draw(image)
        pen.line((center-6, 3, center+3, 3), 11)
        pen.line((center-7, 4, center-5, 4), 11)
        pen.line((center-radius, 8, center+radius-1, 8), 1)
        pen.rectangle((center-4, 13, center+3, 16), 1)
        pen.rectangle((center-3, 14, center+2, 15), 12)
        pen.line((center-2, 15, center+1, 15), 1)
        for x in (center-radius, center+radius-6):
            pen.rectangle((x, 9, x+5, 11), 1)
            for dx in (1, 4):
                pen.point((x+dx, 9), 12)
                pen.point((x+dx, 10), 4)
    hero = [straight, left, left.transpose(Image.Transpose.FLIP_LEFT_RIGHT)]
    traffic = [straight.resize(size, Image.Resampling.NEAREST)
               for size in ((8, 6), (16, 10), (24, 16), (32, 22))]
    for i, image in enumerate(hero + traffic + [sharp, sharp.transpose(Image.Transpose.FLIP_LEFT_RIGHT)]):
        body = 1 if 3 <= i < 7 else 2
        colors = [3, 3, body, 3, 2, 3, 1, 1, 1, 1, 1, 1, 1, body, 1, 2, 0]
        yield image.point(colors + [0] * (256 - len(colors)))


DEPTHS = [*range(4, 20), 21, *range(24, 43, 2), 45, 48, 51, 54, 57]


def vehicles():
    with Image.open(SRC.parent / "ref" / "Retro Vehicle Sprite Sheet.png") as sheet:
        for kind, box in enumerate(((383, 86, 594, 213), (387, 522, 589, 671),
                                    (383, 305, 594, 429), (424, 762, 539, 917))):
            width = (32, 30, 32, 16)[kind]
            source = sheet.crop(box).resize((width, 22), Image.Resampling.LANCZOS)
            image = Image.new("L", (32, 22))
            for i, (r, g, b, a) in enumerate(source.get_flattened_data()):
                if a < 108:
                    continue
                if r > 1.45*g and r > 90:
                    color = 2
                elif max(r, g, b) > (82, 115, 114, 100)[kind]:
                    color = 1
                else:
                    color = 3
                image.putpixel(((32-width)//2+i%width, i//width), color)
            pen = ImageDraw.Draw(image)
            if kind == 3:
                pen.ellipse((13, 0, 18, 5), 1, 3)
                pen.line((14, 3, 17, 3), 3)
                pen.rectangle((14, 9, 17, 10), 2)
            else:
                pen.rectangle((13, 14, 18, 15), 1)
                pen.line((12, 4, 18, 4), 1)
                for x in (4, 24):
                    pen.line((x, 10, x+3, 10), 2)
                    pen.point((x, 10), 1)
            yield [image.resize(size, Image.Resampling.NEAREST)
                   for size in ((8, 6), (16, 10), (24, 16), (32, 22))]


# Traffic directories share the space after the road refresh lists.
FLEET = ((9, 0xe000), (1, 0xee00), (6, 0x8f00), (7, 0xf200))


def car_code(shift=0, vehicle=None, visible=None):
    sprites = list(cars())
    frames = sprites[:3] + [None]*4 + sprites[3:7] + [None]*14 + sprites[7:]*2 + sprites[1:3]
    origin = 0xe000 if shift else 0x8000
    if vehicle == -1:
        origin = 0x9500
        frames = [None]*128
        frames[6::32] = list(blasts())
    elif vehicle is not None:
        origin = FLEET[vehicle][1]
        frames = [None]*128
        fleet = list(vehicles())[vehicle]
        for pose, height, alignment in visible:
            image = fleet[pose-3]
            index = pose if height == image.height else height + (10 if pose == 3 else 15)
            padded = Image.new("L", (image.width+8, height))
            padded.paste(image, (alignment, 0))
            frames[index + 16*alignment] = padded
    code = [f".org {origin}",
            "    .word " + ", ".join(f"car_{i}" if frames[i] and (not shift or i < 3 or i >= 25) else "0"
                                     for i in range(len(frames)))]
    for number, sprite in enumerate(frames):
        index = number % 32
        if sprite is None or shift and 3 <= index < 25:
            continue
        code.append(f"car_{number}:")
        if 7 <= index < 11:
            sprite = Image.new("L", (sprite.width+8, sprite.height))
        elif index >= 27:
            # Steady steering moves 2 or 4 pixels. Overwrite the union of
            # both footprints in one pass when no traffic is underneath.
            start = shift
            if index % 2 == 0 and shift < 4:
                code.append("    dcr h")
                start += 8
            width = (start + 40 + (4 if index % 2 else 0) + 7) & ~7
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
                top, bottom = 0, sprite.height
                if vehicle is not None:
                    column = sprite.crop((x, 0, x+8, sprite.height))
                    bounds = column.point(lambda v: v & bit).getbbox()
                    if not bounds:
                        continue
                    top, bottom = bounds[1], bounds[3]
                skip = sprite.height - bottom
                if skip > 3:
                    code.extend(["    mov a, d", f"    adi {skip}", "    mov l, a"])
                else:
                    code.append("    mov l, d")
                    code.extend(["    inr l"] * skip)
                for y in reversed(range(top, bottom)):
                    # Clip the old footprint to the previously visible road.
                    if index in (7, 8):
                        code.extend(["    mov a, l", "    cmp e", f"    jnc clipped_{index}_{plane}_{x}"])
                    pixels = [sprite.getpixel((x + j, y)) for j in range(8)]
                    mask = sum(128 >> j for j, p in enumerate(pixels) if not p)
                    value = sum(128 >> j for j, p in enumerate(pixels) if p & bit)
                    if 7 <= index < 11:
                        code.append("    mov m, b")
                    elif vehicle is not None and not value:
                        # Old traffic is erased before either vehicle is drawn.
                        pass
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
                    if y > top:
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
            threshold = 4 if y < 20 else bayer[y % 4][x % 4]
            image.putpixel((x, y), sky.getpixel((x, y)) > threshold)
    image.paste(0, (0, 16, 256, 20))
    return image


def overlay_data(image):
    # The blitter traverses each plane in 16-row strips, bottom first.
    assert image.width % 8 == image.height % 16 == 0
    data = bytearray()
    for top in range(0, image.height, 16):
        for bit in (2, 1):
            plane = image.crop((0, top, image.width, top+16)).point(
                lambda p: 255 if p & bit else 0, "1").tobytes()
            stride = image.width//8
            for x in range(stride):
                data.extend(plane[x::stride][::-1])
    return data


def race_gate(finish):
    image = Image.new("L", (112, 48))
    pen = ImageDraw.Draw(image)
    for x in (2, 102):
        pen.rectangle((x, 16, x+7, 47), 3)
        for y in range(20, 46, 6):
            pen.line((x+1, y, x+6, y+5), 1)
            pen.line((x+1, y+5, x+6, y), 1)
    pen.rectangle((0, 0, 111, 19), 3)
    pen.rectangle((1, 1, 110, 18), 1)
    pen.rectangle((18, 2, 93, 17), 3 if finish else 2)
    for x in (2, 94):
        for i in range(4):
            for j in range(4):
                if (i+j) % 2:
                    pen.rectangle((x+i*4, 2+j*4, x+i*4+3, 5+j*4), 3)
    title = "FINISH" if finish else "START"
    text(image, 57-4*len(title), 5, title, 1)
    if not finish:
        pen.rectangle((31, 19, 80, 28), 3)
        for x in range(33, 80, 10):
            pen.ellipse((x, 20, x+6, 26), 2)
            pen.point((x+2, 21), 1)
        with Image.open(SRC.parent / "ref" / "Retro Racing Flag Girl Sprite Sheet.png") as sheet:
            flag = cutout(sheet, (54, 0, 414, 470), (21, 27))
            flag = flag.point([1,3,3,3,2,3,1,1,3,1,3,1,1,3,1,2,0] + [0]*239)
            image.paste(flag, (11, 21), flag.point(lambda p: 255 if p else 0))
    return image


def gate_code(finish, clear=False):
    # Group identical vertical pairs so one LXI feeds many SHLDs.
    data = overlay_data(race_gate(finish))
    other = overlay_data(race_gate(not finish))
    stores = {}
    for i in range(0, len(data), 2):
        strip, pos = divmod(i, 448)
        plane, pos = divmod(pos, 224)
        column, row = divmod(pos, 16)
        addr = 0xa9a2 + plane*8192 + column*256 + row - strip*16
        value = int.from_bytes(data[i:i+2], "little")
        if value or (not finish and any(other[i:i+2])):
            stores.setdefault(0 if clear else value, []).append(addr)
    for value, addresses in stores.items():
        yield f"    lxi h, {value}"
        for addr in addresses:
            yield f"    shld {addr}"
    yield "    ret"


def scenery():
    sign, _, fence, _ = roadside()
    billboard, cone, tires, flag = street()
    with Image.open(ATLAS) as sheet:
        barrier = cutout(sheet, (705, 800, 897, 912), (32, 22))
    for item in (sign, sign.transpose(Image.Transpose.FLIP_LEFT_RIGHT), billboard,
                 cone, tires, flag, fence, barrier):
        source = item.point([1,3,3,3,2,3,1,1,3,1,3,1,1,3,1,2,0] + [0]*239)
        for width, height in ((10, 7), (16, 11), (24, 16)):
            image = Image.new("L", (24, 16))
            image.paste(source.resize((width, height), Image.Resampling.NEAREST),
                        ((24-width)//2, 16-height))
            if item is tires:
                pen = ImageDraw.Draw(image)
                left = (24-width)//2
                for y in range(17-height, 16, max(2, height//3)):
                    pen.line((left+2, y, left+width//2, y), 1)
                    pen.line((left+1, y+1, left+width//2, y+1), 2)
            yield image


def prop_code(first):
    yield "    .word " + ", ".join(f"prop_{i}" for i in range(first, first+12))
    for index, image in enumerate(scenery()):
        if not first <= index < first+12:
            continue
        yield f"prop_{index}:"
        column = 0
        data = overlay_data(image)
        for i, value in enumerate(data):
            if not value:
                continue
            x, y = divmod(i, 16)
            if x >= 3:
                x += 29
            if x != column:
                if x-column <= 2:
                    for _ in range(x-column):
                        yield "    inr h"
                else:
                    yield "    mov a, h"
                    yield f"    adi {x-column}"
                    yield "    mov h, a"
                column = x
            if not y:
                yield "    mov l, d"
            elif data[i-1]:
                yield "    inr l"
            else:
                yield f"    mvi a, {y}"
                yield "    add d"
                yield "    mov l, a"
            yield f"    mvi m, {value}"
        yield "    ret"


def scene_props(t):
    # Keep the shoulders clear of the player band and the gantry.
    if t < 5 or t >= 122:
        return []
    drop = round(11 * (1 - math.cos(math.pi * min(t, 96) / 48)))
    sweep = 64 - abs(2*(t%64)-64)
    heading = min(60, round(sweep*1.2)) * (1 if t < 64 else -1)
    bend = -round(heading/6)
    props = []
    for side in (-1, 1):
        age = (t + (8 if side == 1 else 0)) % 16
        y = drop + 4 + round(age*(29-drop)/15)
        z = profile(t)[y]
        mid = 128 + ((64-z)*heading*4 + bend*z*(65-z)//2)//256
        n = lanes(t, y)
        outside = 2 if (n == 4 or side == 1 and n == 3) else 1
        # Leave room for the byte-aligned erase footprints around traffic.
        clearance = (72 if side == 1 else 48) if y >= 12 else 32
        x = mid + side*max(clearance, outside*lane_width(z) + 30 + z//4)
        if side < 0 and n >= 3:
            x -= 16
        x = (x-8)//8*8
        if not 0 <= x <= 232:
            continue
        kind = (t//16 + (3 if side == 1 else 0)) % 8
        if kind < 2:
            kind = int(heading < 0)
        props.append((kind*3 + age//6, x, 126+y))
    return props


def blasts():
    colors = [3,3,3,3,2,3,1,1,1,1,1,1,1,3,1,2,0]
    for frame in explosions():
        yield frame.point(colors + [0]*239)


def circuit():
    # Sample the circuit by distance, from the start line to the finish.
    points = [(199, 49), (180, 49), (175, 44), (175, 33), (184, 24),
              (196, 24), (203, 31), (214, 31), (224, 15), (239, 15),
              (245, 22), (245, 36), (231, 50), (211, 50)]
    lengths = [math.dist(a, b) for a, b in zip(points, points[1:])]
    for i in range(128):
        distance = i * sum(lengths) / 127
        for j, length in enumerate(lengths):
            if distance <= length or j == len(lengths)-1:
                a, b = points[j:j+2]
                yield tuple(round(x + (y-x)*distance/length) for x, y in zip(a, b))
                break
            distance -= length


def dashboard():
    panel = Image.new("L", (256, 64), 3)
    pen = ImageDraw.Draw(panel)
    pen.line((0, 0, 255, 0), 2)
    pen.line((0, 62, 255, 62), 2)
    for left, right in ((3, 99), (102, 158), (161, 252)):
        pen.rounded_rectangle((left, 3, right, 59), 5, outline=0)
    for x, y, label in ((16, 10, "SPEED"), (43, 26, "KMH"), (77, 10, "GEAR"),
                        (9, 39, "RPM"), (109, 10, "LAP"), (109, 30, "TIME"),
                        (147, 43, "S"), (169, 8, "CIRCUIT"), (197, 38, "S"), (210, 38, "F")):
        text(panel, x, y, label, 1, 1)
    for x in range(24, 96, 8):
        pen.line((x, 41, x+5, 41), 2 if x >= 80 else 0)
    route = list(circuit())
    for width, color in ((9, 1), (7, 3)):
        pen.line(route, color, width=width, joint="curve")
    for x, y in route:
        pen.rectangle((x-1, y, x+1, y+1), 3)
    for x in (201, 208):
        for y in range(46, 54):
            pen.point((x+y%2, y), 1)
    return panel


def instrument_tables():
    yield "digits:"
    for value in range(10):
        glyph = Image.new("1", (8, 10), 1)
        text(glyph, 1, 0, str(value), 0, 2)
        yield "    .byte " + ",".join(map(str, glyph.tobytes()[::-1]))
    yield "course:"
    for x, y in circuit():
        mask = 192 >> min(x % 8, 6)
        yield f"    .byte {x//8}, {62-y}, {mask}"


def profile(t):
    # The horizon cuts into the distant band. Taper the shift to zero
    # at physical row 40 so the foreground does not need reprojecting.
    drop = round(11 * (1 - math.cos(math.pi * min(t, 96) / 48)))
    # A step that shifts the town holds the crest shape constant.
    strength = min(t, 96-t) - drop
    depths = []
    for y in range(40):
        valley = max(0, (28 - abs(t - 100) - abs(20 - y) * 3 // 2) // 4)
        crest = min(y//2, max(0, (strength*9 - 6*y)//13))
        depths.append(-1 if y < drop else y - crest - valley)
    return depths


def profiles(early, positions=None, visible=None):
    data = bytearray()
    for t in range(128):
        # Bend changes happen on whole steps. Offset the more expensive
        # depth changes by half a step so they don't hit the same frame.
        step = (t - early) % 128
        depths = profile(step)
        previous = profile((step - 1) % 128)
        drop = depths.count(-1)
        record = bytearray(64)
        # Bit 7 selects the slow path for skipped, repeated or remapped
        # samples. Bit 6 draws twice; the low bits address previous[y].
        record[:40] = bytes([128]) * 40
        for y, z in enumerate(depths):
            if z < 0:
                continue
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
        struct.pack_into("<bBBb", record, 40, -drop, 130-drop, heading & 255, bend)
        record[52] = (4*round(heading/10)) % 256
        record[53] = 1 if t < 5 else 2 if t >= 122 else 0
        for i, (sprite, x, bottom) in enumerate(scene_props(t)):
            struct.pack_into("<HH", record, 54+i*4, 2*sprite,
                             (160+x//8)*256 + 255-bottom)
        columns = []
        for slot in range(2):
            vehicle = ((t+1)//16 + slot) % 4
            z = DEPTHS[(t+1)%16 + (0 if slot else 16)]
            y = next((i for i, depth in enumerate(depths) if depth >= z), z)
            if z < depths[drop]:
                y = drop + 2 * (z - depths[drop])
            assert y + 6 <= 64
            # The tire contact is five rows below the depth anchor. Use
            # that row's actual projected width and bend, even on hills.
            contact = max(drop, y+5)
            ground = depths[contact] if contact < 40 else contact
            side = 1 if vehicle & 1 else -1
            pose = 3 + sum(min(z, y-drop) >= limit for limit in (10, 24, 40))
            width = (pose-2)*8
            curve = (128+heading)*256 + bend*ground*(65-ground)//2
            # Anchor to the rendered center, then round the lane offset
            # symmetrically so both tire tracks stay within one pixel.
            lane = side * round(lane_width(ground)/4)
            xs = [(curve + (pan-heading)*4*ground)//512 + lane - width//4
                  for pan in range(-10, 11)]
            assert 0 <= min(xs) <= max(xs) and max(xs)//4 + pose-1 <= 32
            columns.append(xs)
            height = min((6, 10, 16, 22)[pose-3], 6+y-drop)
            if visible is not None and height > 0:
                visible[vehicle].update((pose, height, 2*(x%4)) for x in xs)
            struct.pack_into("<BBB", record, 44+slot*3, 124-y, pose, FLEET[vehicle][1] >> 8)
            record[50+slot] = min(xs)
        # Two four-bit offsets in units of two pixels.
        if positions is not None:
            for i, (near, far) in enumerate(zip(*columns)):
                assert near-record[50] < 16 and far-record[51] < 16
                positions[i*256+phase] = near-record[50] + 16*(far-record[51])
        data.extend(record)
    return data


def refresh_tables(road):
    # Only a change of layout or source depth needs this slow path. Bake
    # the union of possible changes, not the span between the two curbs.
    updates = {}
    records = (profiles(True), profiles(False))

    def center(t, half, pan, z):
        h, b = struct.unpack_from("bb", records[half], t*64+42)
        return 128 + 2*(((64-z)*h*4 + pan*4*z + b*z*(65-z)//2)//512)

    for t in range(128):
        current = profile(t) + list(range(40, 64))
        previous = profile((t - 1) % 128) + list(range(40, 64))
        for y, (z, w) in enumerate(zip(current, previous)):
            n, old = lanes(t, y), lanes(t - 1, y)
            if z < 0 or (n, z) == (old, w):
                continue
            positions = set()
            for pan in range(-10, 11):
                mid = center(t, 1, pan, z)
                for prev in range(max(-10, pan-1), min(10, pan+1)+1):
                    positions.add((mid, center(t, 0, prev, w)))
            for mid, before in positions:
                for a, b in ((2, 4), (3, 4), (3, 5)):
                    pose = (mid & 6) + (((PAINT[z]-8*t-b)&8)>>3)
                    mark = ((PAINT[w]-8*t-a)&8)>>3
                    changes = updates.setdefault((z, n, pose), set())
                    old_row = road[old,w] if w >= 0 else [[bytes(64)]*2]*8
                    seq = transition(road[n,z], pose, (before-mid)//2, mark, old_row)
                    for x, *values in seq:
                        changes.update((x+i, v) for i, v in enumerate(values)
                                       if 0 <= mid//8+x%96+i-32 < 32)
    for bank in range(8):
        base = 0xe000 if bank & 1 else 0x8000
        data = bytearray(1024)
        pointers = {}
        for (z, n, pose), changes in sorted(updates.items()):
            if z//16 != bank//2:
                continue
            seq = tuple(sorted((x, v) for x, v in changes if (x < 96) == bool(bank & 1)))
            if seq not in pointers:
                pointers[seq] = base + len(data)
                for x, value in seq:
                    data.extend((96+x, value))
                data.append(0)
            struct.pack_into("<H", data, (z%16)*64 + (n-2)*16 + pose*2, pointers[seq])
        data += bytes(len(data)%2)
        yield bank//2, 1 if bank & 1 else -1, data


def bake():
    OUT.mkdir(exist_ok=True)
    panel = dashboard()
    data = bytearray()
    for bit in (2, 1):
        layer = panel.point(lambda v: 255 if v & bit else 0, "1").tobytes()
        for x in range(32):
            data.extend(layer[x::32][::-1])
    (OUT / "PANEL.BIN").write_bytes(data)
    road = {}
    for n in (2, 3, 4):
        rows = list(road_rows(n))
        for z in range(64):
            road[n, z] = [[rows[z*8 + p//2 + (p&1)*4].point(
                lambda v: 255 if v & bit else 0, "1").tobytes() for bit in (8, 4)] for p in range(8)]
    banks = [[] for _ in range(8)]
    init = ["initial_road:", "    mvi c, 255"]
    pieces = {}
    for z in range(64):
        planes = road[lanes(127, z), z]
        for plane, pixels in enumerate(planes[0]):
            if not plane:
                full = [x for x, v in enumerate(pixels[16:48]) if v == 255]
                init.extend([f"    lxi h, {(128 + full[0]) * 256 + 129 - z}",
                             f"    call fill_{len(full)}"])
            for x, value in enumerate(pixels[16:48]):
                if value and (plane or value != 255):
                    init.extend([f"    lxi h, {(128 + 96 * plane + x) * 256 + 129 - z}",
                                 f"    mvi m, {value}"])
        for n in (2, 3, 4):
            for pose in range(8):
                for index in range(6):
                    seq = transition(road[n,z], pose, index//2 - 1, index&1)
                    banks[z//8].append(seq)
    counts = Counter(p for bank in banks for seq in bank for p in seq)
    for bank in banks:
        for i, seq in enumerate(bank):
            expanded = []
            for piece in seq:
                if len(piece) == 3 and counts[piece] < 9:
                    x, a, b = piece
                    expanded.extend([(x, a), (x+1, b)])
                else:
                    expanded.append(piece)
            bank[i] = tuple(sorted(expanded, key=lambda p: (counts[p], p)))
            for piece in expanded:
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
    initial = assemble("INITIAL", [".org 0xd800", *init, "    ret"])
    table = ['drivers_name: .text "DRIVERS BIN"',
             f"drivers_load: .word drivers_name, 0x8000, {len(actors) + len(actors) % 2}",
             "    .byte 0"]
    for bank, entries in enumerate(banks):
        name = f"PATCH{bank}"
        data = assemble(name, bank_code(entries, addresses, bank))
        if bank == 0:
            data += bytes(0x3800 - len(data)) + initial
        if bank == 1:
            pixels = skyline().tobytes()
            data += bytes(0x3800 - len(data)) + b"".join(pixels[x::32][::-1] for x in range(32))
        if bank == 2:
            data += bytes(0x3800-len(data))
            town = skyline().crop((0, 20, 256, 36))
            for shift in (0, 4):
                pixels = ImageChops.offset(town, shift, 0).tobytes()
                data += b"".join(pixels[x::32][::-1] for x in range(32))
        if len(data) > 16384:
            raise ValueError(f"{name} exceeds executable window: {len(data)}")
        (OUT / (name + ".BIN")).write_bytes(data + bytes(len(data) % 2))
        table.extend([f'file_{bank}: .text "{name}  BIN"',
                      f"load_{bank}: .word file_{bank}, 0xa000, {len(data) + len(data) % 2}",
                      "    .byte 0"])
    table.extend([".align 4096", f'stores: .incbin "{OUT.as_posix()}/STORES.BIN"',
                  ".if stores != 0x2000", '    .error "transition target base moved"', ".endif"])
    extras = list(refresh_tables(road))
    positions = bytearray(21*256)
    visible = [set() for _ in FLEET]
    extras.extend([(4, -1, positions), (4, 1, b"")])
    extras.extend([(6, -1, profiles(True, positions, visible)), (7, -1, profiles(False, positions, visible))])
    for vehicle, (index, origin) in enumerate(FLEET):
        bank, window, data = extras[index]
        offset = origin % 8192
        assert len(data) <= offset
        program = assemble(f"HILL{index}", car_code(vehicle=vehicle, visible=visible[vehicle]))
        extras[index] = bank, window, data.ljust(offset, b"\0") + program + bytes(len(program)%2)
    for index, offset, art in (
        (0, 0x1200, assemble("START", list(gate_code(False)))),
        (0, 0x1a00, assemble("CLEAR", list(gate_code(False, clear=True)))),
        (4, 0x1800, assemble("FINISH", list(gate_code(True)))),
        (8, 0x1500, assemble("BLAST", car_code(vehicle=-1))),
        (9, 0x1600, assemble("PROPS", [".org 0xf600", *prop_code(12)])),
    ):
        bank, window, data = extras[index]
        assert len(data) <= offset, (index, len(data), offset)
        extras[index] = bank, window, data.ljust(offset, b"\0") + art + bytes(len(art)%2)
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
    table.append("prop_table:")
    table.extend(prop_code(0))
    table.append("read_profile:")
    table.extend(["    di", "    sphl"])
    for field, size in (("destinations", 40), ("next_height", 2), ("heading", 2),
                        ("traffic_y", 8), ("next_sky", 10)):
        for i in range(0, size, 2):
            table.append("    pop h")
            if field == "heading":
                table.extend(["    mov a, l", "    sta heading", "    mov a, h", "    sta bend"])
            else:
                table.append(f"    shld {field} + {i}")
    table.extend(["profile_sp: lxi sp, 0", "    ei", "    jmp profile_done"])
    table.extend(instrument_tables())
    (OUT / "scanlines.asm").write_text("\n".join(table) + "\n", encoding="ascii")


if __name__ == "__main__":
    bake()
