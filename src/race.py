"""Vector artwork for the skyline, road, dashboard and vehicles."""
from pathlib import Path

from PIL import Image, ImageDraw

COLORS = [(73, 182, 0), (0, 0, 0), (0, 73, 85), (36, 36, 85),
          (219, 36, 0), (36, 73, 255), (146, 182, 255), (146, 219, 170),
          (109, 109, 170), (182, 182, 170), (36, 109, 255), (219, 219, 255),
          (255, 255, 255), (36, 146, 85), (73, 146, 255), (255, 73, 0)]
SRC = Path(__file__).parent
FONT = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ", (
    "75557", "26227", "71747", "71717", "55711", "74717", "74757", "71122", "75757", "75717",
    "25755", "65656", "74447", "65556", "74647", "74644", "74557", "55755", "72227", "11157",
    "55655", "44447", "57755", "57775", "75557", "75744", "75573", "75655", "74717", "72222",
    "55557", "55552", "55775", "55255", "55222", "71247")))


def text(image, x, y, string, color=12, scale=2):
    for char in string:
        if char != " ":
            for j, row in enumerate(FONT[char]):
                for i in range(3):
                    if int(row) & (4 >> i):
                        a, b = x + i * scale, y + j * scale
                        image.paste(color, (a, b, a + scale, b + scale))
        x += scale * 4


def road_rows():
    for z in range(64):
        half = 12 + z * 2
        for marked in (False, True):
            for shift in (0, 2, 4, 6):
                row = Image.new("L", (512, 1))
                mid = 256 + shift
                edge = 1 + z // 5
                row.paste(4 if marked else 12, (mid - half - edge, 0, mid + half + edge, 1))
                row.paste(8, (mid - half, 0, mid + half, 1))
                if marked:
                    width = 1 + z // 11
                    for x in (mid - half // 3, mid + half // 3):
                        row.paste(12, (x - width // 2, 0, x - width // 2 + width, 1))
                yield row


def panorama():
    im = Image.new("L", (256, 256), 1)
    with Image.open(SRC / "skyline.png") as sky:
        im.paste(Image.frombytes("L", sky.size, sky.tobytes()), (0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 126, 255, 189), 0)
    for x, label in [(8, "TURBO"), (112, "SPEED"), (176, "DISTANCE")]:
        text(im, x, 194, label)
    for x, label in [(8, "SCORE"), (112, "TIME"), (184, "DAMAGE")]:
        text(im, x, 224, label)
    for x, y, label in [(139, 210, "KMH"), (131, 244, "SEC"), (32, 210, "X"),
                        (184, 249, "R 1    S 1"), (80, 199, "H"), (80, 241, "L")]:
        text(im, x, y, label, scale=1)
    d.rectangle((174, 204, 241, 217), outline=12)
    d.ellipse((10, 205, 24, 218), outline=4)
    for points in [[17, 211, 18, 206, 22, 208], [17, 211, 22, 214, 18, 217],
                   [17, 211, 12, 214, 12, 209]]:
        d.polygon(points, 12)
    return im


def coupe(sheet, turning):
    box = (488, 225, 845, 422) if turning else (926, 226, 1250, 421)
    source = sheet.crop(box).resize((40, 22), Image.Resampling.LANCZOS)
    im = Image.new("L", (40, 24), 16)
    for y in range(22):
        for x in range(40):
            r, g, b, a = source.getpixel((x, y))
            if a < 128:
                continue
            if r > g * 1.5 and r > 90:
                color = 15 if g > 55 else 4
            elif max(r, g, b) - min(r, g, b) < 32 and r > 65:
                color = 11 if r > 130 else 9
            elif g > r + 12 and g >= b - 8:
                color = 7 if g >= 131 else 13 if g >= 77 else 2
            else:
                color = 1 if b < 48 else 3 if b < 80 else 8
            im.putpixel((x, y), color)
    # Restore details smaller than a pixel after filtering the source sheet.
    d = ImageDraw.Draw(im)
    for x in ((12, 33) if turning else (4, 29)):
        d.line((x, 9, x + 6, 9), 15)
        d.line((x + 1, 9, x + 2, 9), 12)
        d.line((x, 10, x + 6, 10), 4)
    for x in ((13, 33) if turning else (7, 29)):
        for dx in (0, 3):
            d.line((x + dx, 17, x + dx + 1, 17), 9)
            d.point((x + dx, 18), 1)
    return im


def boost(car, turning):
    im = car.copy()
    d = ImageDraw.Draw(im)
    for x in ((15, 34) if turning else (9, 31)):
        d.polygon([(x - 2, 18), (x + 2, 18), (x, 23)], 15)
        d.line((x, 18, x, 20), 12)
    return im


def artwork():
    with Image.open(SRC.parent / "ref" / "Pixel Art Sports Car Turning Sprite Sheet.png") as sheet:
        straight, left = coupe(sheet, False), coupe(sheet, True)
    cars = []
    for front, turn in [(straight, left), (boost(straight, False), boost(left, True))]:
        cars.extend([front, turn, turn.transpose(Image.Transpose.FLIP_LEFT_RIGHT)])
    groups = {"CAR": cars}
    # Body colors differ only in bit 0 so both liveries share three compiled planes.
    blue = straight.point(lambda p: {2: 5, 13: 14, 7: 11}.get(p, p))
    red = straight.point(lambda p: {2: 4, 13: 15, 7: 11}.get(p, p))
    drum = Image.new("L", (32, 24), 16)
    d = ImageDraw.Draw(drum)
    d.rectangle((9, 1, 22, 23), 9, 1)
    d.rectangle((11, 2, 13, 22), 8)
    for y in (2, 9, 17):
        d.rectangle((9, y, 22, y + 2), 1)
    groups["TRAFFIC"] = [obj.resize((w, h), Image.Resampling.NEAREST)
                         for obj in (blue, red, drum)
                         for w, h in [(8, 6), (16, 10), (24, 16), (32, 22)]]
    groups["DIGIT"] = []
    for n in range(10):
        im = Image.new("L", (8, 10), 1)
        text(im, 0, 0, str(n), 15)
        groups["DIGIT"].append(im)
    groups["GEAR"] = []
    for y in (20, 0):
        im = Image.new("L", (8, 32), 1)
        d = ImageDraw.Draw(im)
        d.rectangle((1, 0, 6, 31), outline=4)
        d.rectangle((0, y, 7, y + 10), 15)
        d.rectangle((1, y + 3, 6, y + 5), 12)
        groups["GEAR"].append(im)
    groups["BAR"] = [Image.new("L", (8, 10), 1) for _ in range(3)]
    groups["BAR"][1].paste(4, (0, 0, 8, 10))
    groups["BAR"][2].paste(15, (1, 0, 7, 10))
    groups["NOTICE"] = []
    for message in ("TIME OUT  SPACE", "WRECKED   SPACE", "FINISH    SPACE"):
        for i in range(0, 15, 5):
            im = Image.new("L", (40, 12), 1)
            text(im, 1, 1, message[i:i+5])
            groups["NOTICE"].append(im)
    return panorama(), groups
