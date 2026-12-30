"""Extra 8 KiB executable sprite pages for the expanded race."""
from PIL import Image, ImageDraw

from race import SRC, cutout

SIZES = ((8, 6), (12, 8), (16, 10), (20, 12), (24, 16), (28, 18), (32, 22))
PORTS = (0x20, 0x21, 0x40, 0x41, 0x80, 0x81)


def models(cars, hazards):
    base = list(cars)
    for i in (0, 2):
        car = base[i].copy()
        pen = ImageDraw.Draw(car)
        pen.rectangle((2, 8, 29, 17), 3 if i else 1)
        pen.rectangle((4, 10, 27, 15), 1 if i else 2)
        pen.line((1, 5, 30, 5), 3)
        pen.line((2, 4, 29, 4), 1)
        for x in (5, 24):
            pen.line((x, 5, x, 8), 3)
            pen.rectangle((x-1, 11, x+2, 13), 2 if i else 3)
            pen.point((x, 12), 1)
        pen.rectangle((13, 9, 18, 16), 3)
        for y, row in enumerate(("010", "110", "010", "010", "111") if not i
                                else ("111", "001", "111", "100", "111")):
            for x, lit in enumerate(row):
                if lit == "1":
                    pen.point((14+x, 10+y), 1)
        base.append(car)
    base.extend(hazards)
    return [[car.resize(size, Image.Resampling.NEAREST) for size in SIZES] for car in base]


def marshal(frame):
    with Image.open(SRC.parent / "ref" / "Retro Racing Flag Girl Sprite Sheet.png") as sheet:
        x, y = frame % 4 * 384, frame // 4 * 512
        sprite = cutout(sheet, (x, y, x+384, y+478), (32, 40))
    return sprite.point([1,3,3,3,2,3,1,1,3,1,3,1,1,3,1,2,0] + [0]*239)


def roadside_model(kind, age):
    image = Image.new("L", (24, 32))
    pen = ImageDraw.Draw(image)
    if kind == 0:
        pen.rectangle((10, 16, 13, 31), 3)
        pen.line((10, 21, 10, 30), 1)
        for y, w in ((0, 6), (5, 9), (10, 11)):
            pen.polygon(((11, y), (11-w, y+13), (11+w, y+13)), 3)
            pen.line((11, y, 12-w, y+11), 1)
            for j in range(w//2):
                pen.point((11+j, y+7+2*(j%2)), 1)
    elif kind == 1:
        pen.line((17, 31, 17, 5, 13, 1, 5, 1), 3, 3)
        pen.line((16, 28, 16, 5, 13, 2, 5, 2), 1)
        pen.rectangle((2, 3, 11, 6), 3)
        pen.rectangle((3, 4, 10, 6), 1)
        pen.rectangle((14, 26, 20, 31), 3)
        pen.line((14, 28, 20, 28), 2)
    else:
        pen.rectangle((2, 5, 23, 31), 3)
        pen.rectangle((6, 1, 18, 5), 2)
        pen.line((2, 5, 23, 5), 1)
        for x in range(4, 23, 5):
            for y in range(8, 28, 5):
                pen.rectangle((x, y, x+2, y+2), 2 if (x+y)%3 else 1)
        pen.rectangle((10, 27, 15, 31), 1)
    w = (6, 9, 12, 16, 20, 24)[age]
    h = (8, 12, 16, 20, 26, 32)[age]
    canvas = Image.new("L", (24, 32))
    canvas.paste(image.resize((w, h), Image.Resampling.NEAREST), ((24-w)//2, 32-h))
    return canvas


def sprites(images, masked):
    yield ".org 0x8000"
    yield "    .word " + ",".join(f"shape{i}" for i in range(len(images)))
    for i, (image, shift) in enumerate(images):
        yield f"shape{i}:"
        width = (image.width+13)//8 if masked else image.width//8
        padded = Image.new("L", (8*width, image.height))
        padded.paste(image, (shift, 0))
        alpha = padded.point(lambda p: 0 if p else 255, "1").tobytes()
        for plane, bit in enumerate((2, 1)):
            pixels = padded.point(lambda p: 255 if p & bit else 0, "1").tobytes()
            if plane:
                yield "    mov a, h"
                yield f"    adi {33-width}"
                yield "    mov h, a"
            for x in range(width):
                if x:
                    yield "    inr h"
                last = None
                for row in range(image.height):
                    pos = (image.height-1-row)*width+x
                    mask, value = alpha[pos], pixels[pos]
                    if mask == 255 or not masked and not value:
                        continue
                    if last is None or row-last > 3:
                        yield "    mov l, d"
                        if row:
                            yield f"    mvi a, {row}"
                            yield "    add l"
                            yield "    mov l, a"
                    else:
                        for _ in range(row-last):
                            yield "    inr l"
                    last = row
                    if masked and mask:
                        yield "    mov a, m"
                        if mask | value != 255:
                            yield f"    ani {mask}"
                        if value:
                            yield f"    ori {value}"
                        yield "    mov m, a"
                    elif value in (0, 255):
                        yield "    mov m, c" if value else "    mov m, b"
                    else:
                        yield f"    mvi m, {value}"
        yield "    ret"


def effects():
    for frame in range(8):
        image = Image.new("L", (32, 22))
        pen = ImageDraw.Draw(image)
        for i in range(9):
            x = 15+(-1 if i%2 else 1)*((i*5+frame*2)%15)
            y = (i*7+frame*2)%20
            pen.line((x, y, x+1, y+1), (1, 2, 3)[i%3])
        yield image
    yield from flying_cones()


def tunnel():
    roof = Image.new("L", (256, 48))
    pen = ImageDraw.Draw(roof)
    for side in (-1, 1):
        for y, length, w in ((0, 50, 5), (19, 32, 4), (32, 18, 3), (41, 8, 2)):
            x = 128+side*(length+15)
            pen.line((x, y, x+side*length, y), 1, w)
            pen.line((x, y+4, x+side*length, y+4), 2)
        for offset in (4, 16, 28):
            pen.line((128+side*(124-offset), 0, 128+side*(22-offset//2), 47), 2)
    return roof


def tunnel_code():
    words = {}
    for plane, bit in enumerate((2, 1)):
        pixels = tunnel().point(lambda p: 255 if p & bit else 0, "1").tobytes()
        for x in range(32):
            line = pixels[x::32][::-1]
            for y in range(0, 48, 2):
                value = int.from_bytes(line[y:y+2], "little")
                if value:
                    words.setdefault(value, []).append(0xa082+8192*plane+x*256+y)
    for clear in (False, True):
        yield "clear_tunnel:" if clear else "draw_tunnel:"
        for value, addresses in words.items():
            yield f"    lxi h, {0 if clear else value}"
            for address in addresses:
                yield f"    shld {address}"
        yield "    ret"


def flying_cones():
    for frame in range(4):
        image = Image.new("L", (24, 16))
        cone = Image.new("L", (16, 16))
        pen = ImageDraw.Draw(cone)
        pen.polygon(((7, 0), (9, 0), (13, 13), (3, 13)), 2)
        pen.rectangle((5, 6, 11, 8), 1)
        pen.rectangle((1, 13, 14, 15), 2)
        image.paste(cone.rotate(frame*90), (4, 0))
        yield image
