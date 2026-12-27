"""Original pixel art for the coast road, dashboard and vehicles."""
from random import Random

from PIL import Image, ImageDraw

COLORS = [(65, 218, 68), (0, 0, 0), (37, 73, 85), (35, 36, 85),
          (220, 35, 0), (60, 180, 255), (145, 218, 255), (255, 180, 0),
          (185, 185, 255), (110, 110, 170), (37, 73, 255), (218, 218, 255),
          (255, 255, 255), (0, 145, 85), (36, 109, 170), (255, 73, 0)]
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
                edge = 2 + z // 5
                row.paste(4 if marked else 12, (mid - half - edge, 0, mid + half + edge, 1))
                row.paste(8, (mid - half, 0, mid + half, 1))
                if marked:
                    for x in (mid - half // 3, mid + half // 3):
                        row.paste(12, (x, 0, x + 1 + z // 13, 1))
                yield row


def panorama():
    im = Image.new("L", (256, 256), 5)
    d = ImageDraw.Draw(im)
    rng = Random(63)
    for x, y, w in [(0, 43, 47), (14, 74, 36), (58, 39, 107), (76, 57, 42),
                    (111, 58, 78), (195, 32, 66), (222, 54, 44), (168, 75, 29)]:
        for i in range(w):
            h = int((1 - abs(2 * i / w - 1)) * (4 + (i // 9) % 3 * 2)) + rng.randrange(3)
            d.line((x + i, y - h, x + i, y + rng.randrange(4)), 6)
            if h > 2:
                d.line((x + i, y - h, x + i, y - h // 2), 12)
    for layer in range(2):
        x = -4
        while x < 256:
            w = rng.randint(11, 24)
            y = rng.randint(79, 103) + 10 * layer
            face = rng.choice([8, 12, 9]) if layer else 12
            d.rectangle((x, y, x + w, 125), face)
            d.rectangle((x + w - 4, y + 2, x + w, 125), 1 if layer else 11)
            for j in range(y + 3, 125, 4):
                for i in range(x + 2, x + w - 5, 4):
                    d.rectangle((i, j, i + 1, j + 1), 1 if layer else 6)
            x += w + rng.randrange(1, 6)
    d.rectangle((114, 119, 141, 125), 14)
    for x in range(116, 140, 5):
        d.rectangle((x, 122, x + 2, 125), 1)
    d.rectangle((0, 126, 255, 189), 0)
    d.rectangle((0, 190, 255, 255), 1)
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


def coupe(body, turn=0, flame=False):
    im = Image.new("L", (40, 24), 16)
    d = ImageDraw.Draw(im)
    d.ellipse((1, 18, 38, 22), 9)
    for x in [3, 30]:
        d.rectangle((x, 12, x + 6, 22), 1)
    d.polygon([(0, 18), (1, 10), (7, 6), (12 + turn, 1), (27 + turn, 1),
               (33, 6), (38, 10), (39, 18), (35, 21), (4, 21)], 1)
    d.polygon([(2, 16), (3, 10), (9, 6), (12 + turn, 2), (27 + turn, 2),
               (31, 6), (36, 10), (37, 16), (34, 19), (5, 19)], body)
    d.polygon([(9 + turn, 8), (13 + turn, 3), (26 + turn, 3), (30 + turn, 8)], 1)
    d.line((11 + turn, 7, 26 + turn, 7), 3)
    d.line((13 + turn, 1, 26 + turn, 1), 14)
    d.rectangle((13, 17, 26, 20), 1)
    d.rectangle((15, 18, 24, 19), 3)
    for x in range(14, 27, 3):
        d.point((x, 13), 1)
    for x in (4, 29):
        d.rectangle((x, 11, x + 6, 13), 4)
        d.line((x, 11, x + 5, 11), 15)
        d.line((x, 9, x + 6, 9), 14)
        if flame:
            d.polygon([(x, 19), (x + 4, 23), (x + 6, 19)], 7)
    return im


def artwork():
    groups = {"CAR": [coupe(2, t, f) for f in (False, True) for t in (0, -3, 3)]}
    drum = Image.new("L", (32, 24), 16)
    d = ImageDraw.Draw(drum)
    d.rectangle((9, 1, 22, 23), 9, 1)
    d.rectangle((11, 2, 13, 22), 8)
    for y in (2, 9, 17):
        d.rectangle((9, y, 22, y + 2), 1)
    groups["TRAFFIC"] = [obj.resize((w, h), Image.Resampling.NEAREST)
                         for obj in (coupe(10), coupe(4), drum)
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
