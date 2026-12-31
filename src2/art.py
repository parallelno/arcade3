"""Extra 8 KiB executable sprite pages for the expanded race."""
from PIL import Image, ImageDraw

from race import SRC, cutout

SIZES = ((8, 6), (12, 8), (16, 10), (20, 12), (24, 16), (28, 18), (32, 22))
PORTS = (0x20, 0x21, 0x40, 0x41, 0x80, 0x81)


def blend(a, b, n, steps):
    return sum(round(((a >> shift & mask)*(steps-n)+(b >> shift & mask)*n)/steps) << shift
               for shift, mask in ((0, 7), (3, 7), (6, 3)))


def lighting(out):
    def scene(grass, sky, asphalt, paint, white, red):
        # Both road planes sit behind the same two overlay bits.
        ink = (white, white, red, red, 0, 0)
        return (grass, sky, *ink, asphalt, paint, *ink)

    dawn = scene(18, 159, 90, 247, 237, 78)
    day = scene(42, 217, 155, 255, 255, 15)
    sunset = scene(26, 95, 91, 191, 166, 14)
    night = scene(9, 64, 73, 154, 164, 12)
    image = Image.open(SRC.parent / "ref" / "Loading Screen 256_16_2.png")
    assert image.mode == "P" and image.size == (256, 192) and image.getextrema() == (0, 15)
    rgb = image.getpalette()
    colors = [round(r*7/255) | round(g*7/255) << 3 | round(b*3/255) << 6
              for r, g, b in zip(rgb[:48:3], rgb[1:48:3], rgb[2:48:3])]
    def row(values):
        return "    .byte " + ",".join(map(str, values))
    lines = []
    for label, target in (("splash_fade", colors), ("grid_fade", day)):
        lines.append(label+":")
        for i in range(1, 8):
            lines.append(row(blend(0, c, i, 7) for c in target))
    lines.append("dim_color:")
    lines.append(row(sum(max(0, (c >> s & m)-1) << s for s, m in ((0,7), (3,7), (6,3)))
                     for c in range(256)))
    (out / "colors.asm").write_text("\n".join(lines)+"\n")
    skies = []
    for a, b in ((day, sunset), (sunset, night), (night, dawn), (dawn, day)):
        for i in range(16):
            skies.append(row(blend(x, y, i, 16) for x, y in zip(a, b)))
    (out / "skies.asm").write_text("\n".join(skies)+"\n")
    image.paste(0, (193, 179, 248, 182))
    screen = image.resize((256, 256), Image.Resampling.NEAREST)
    data = bytearray()
    for bit in (8, 4, 2, 1):
        pixels = screen.point(lambda p: 255 if p & bit else 0, "1").tobytes()
        for x in range(32):
            data.extend(pixels[x::32][::-1])
    (out / "SPLASH.BIN").write_bytes(data)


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
        if kind == 2:
            pen.rectangle((10, 13, 13, 31), 3)
            pen.line((10, 28, 10, 19, 5, 13), 1)
        base = 0 if kind == 2 else 16
        for x, y in ((0, 6), (10, 6), (5, 0), (4, 9)):
            y = base + y*(2 if kind == 2 else 1)//2
            pen.ellipse((x, y, x+13, y+11), 3)
            pen.arc((x+1, y+1, x+12, y+10), 170, 265, 1)
            pen.point((x+4, y+4), 1)
    w = (6, 9, 12, 16, 20, 24)[age]
    h = (8, 12, 16, 20, 26, 32)[age]
    canvas = Image.new("L", (24, 32))
    canvas.paste(image.resize((w, h), Image.Resampling.NEAREST), ((24-w)//2, 32-h))
    return canvas


def sprites(images, masked, origin=0x8000):
    yield f".org {origin}"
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
            x = 15+(-1 if i%2 else 1)*(2+frame+i//2)
            y = 9+(i%3-1)*frame+frame*(frame-5)//5
            pen.line((x, y, x+1, y+1), (1, 2, 3)[i%3])
        yield image
    yield from flying_cones()
    with Image.open(SRC.parent / "ref" / "Retro Racing Vehicles Pixel Sprite Sheet.png") as sheet:
        sheet.putalpha(sheet.convert("L").point(lambda p: 255 if p > 6 else 0))
        rider = cutout(sheet, (64, 723, 267, 943), (22, 22))
        bike = rider.point([1,3,3,3,2,3,1,1,3,1,3,1,1,3,1,2,0] + [0]*239)
    for i in range(8):
        frame = Image.new("L", (32, 22))
        frame.paste(bike.rotate(i*45), (5, 0))
        yield frame


def blasts():
    with Image.open(SRC.parent / "ref" / "Retro Pixel Explosion Animation Sheet.png") as sheet:
        for i in range(8):
            x, y = (i%4)*384, (i//4)*512
            source = sheet.crop((x, y, x+384, y+456)).resize((24, 22), Image.Resampling.LANCZOS)
            frame = Image.new("L", (32, 22))
            for j, (r, g, b, a) in enumerate(source.get_flattened_data()):
                if a >= 80:
                    color = 1 if g > 164 else 2 if r > b+60 else 3
                    frame.putpixel((4+j%24, j//24), color)
            for j in range(4):
                frame.putpixel((15+(-1)**j*(6+i+j), (3*j+i*i//5)%22), 1+j%3)
            yield frame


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
