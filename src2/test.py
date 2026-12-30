"""Drive the banked road and two-plane cars, checking VRAM and scanout."""
import math
import random
import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack
from PIL import Image, ImageChops
from bake import (art, blasts, cars, circuit, dashboard, furniture, hazards, race_gate, road_rows, scene_props,
                  scenery, skyline, spins, vehicles)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from race import PAINT, dust, text

AUDIT = "--audit" in sys.argv
BUILD = Path("build/audit" if AUDIT else "build")
TOOLS = Path("tools/local")
LEFT, UP, RIGHT, DOWN = range(0x25, 0x29)


def profile(request, control, state, screen):
    listing = (BUILD / "road.lst").read_text()

    def address(label):
        match = re.search(rf"\b{label}:\s*\n(?:[^\n]*\n)*?^([0-9A-F]{{4}}) ", listing, re.M)
        assert match, label
        return int(match[1], 16)

    idle, frame, cars, wait, commit, irq = map(
        address, ("road_idle", "frame", "draw_cars", "await_horizon", "commit_cars", "irq"))
    foreground, ready = map(address, ("wait_foreground", "foreground_ready"))
    turning, prepare, morph = map(address, ("turning", "load_profile", "morph"))
    car_helpers = address("map_art")
    decor, town, panel, lanes = map(address, ("decorate", "panorama", "instruments", "morph"))
    prop_table, unpack = map(address, ("prop_table", "read_profile"))
    erase = address("clear_rect")
    game, drive, actors = map(address, ("update_lanes", "drive_clock", "town_slot"))
    rng = random.Random(8080)
    samples = waiting = polling = elapsed = last = 0
    start = previous = state()[0]
    intervals = []
    turns = []
    active = []
    began = last_pass = None
    pass_gaps = []
    drivers = interrupts = road = stores = hills = 0
    scenery_samples = skyline_samples = hud_samples = 0
    hill_cost = []
    old_height = request(93, addr=0x15b, len=1)["data"][0]
    repeated = missed = 0
    last_image = screen().tobytes()
    last_count = start
    control()
    for _ in range(6):
        refresh = 0
        while refresh < 200:
            result = request(50, haltExit=True, maxFrames=200 - refresh, maxCycles=rng.randint(600, 1400))
            assert not result["halted"], result
            refresh += result["frames"]
            elapsed += result["cc"]
            samples += 1
            pc = result["pc"]
            polling += idle <= pc < frame
            waiting += wait <= pc < commit or foreground <= pc < ready
            banked_art = False
            if 0x9200 <= pc < 0xa000 or pc >= 0xf600:
                disk1, disk2 = request(93, addr=0x163, len=2)["data"]
                banked_art = disk1 in (64, 66) if pc < 0xa000 else disk2 == 128
            drivers += (cars <= pc < wait or commit <= pc < irq or car_helpers <= pc < prepare
                        or actors <= pc < 0x2000
                        or erase <= pc < town or (not banked_art and (0x8000 <= pc < 0xa000 or pc >= 0xe000)))
            interrupts += irq <= pc < game or pc < 0x100 or turning <= pc < car_helpers or drive <= pc < actors
            road += 0xa000 <= pc < 0xe000
            stores += 0x2000 <= pc < prop_table
            hills += unpack <= pc < turning or prepare <= pc < decor or lanes <= pc < 0x8000 or game <= pc < drive
            scenery_samples += banked_art or prop_table <= pc < unpack or decor <= pc < erase
            skyline_samples += town <= pc < panel
            hud_samples += panel <= pc < lanes
            if began is None and (0x2000 <= pc < prop_table or morph <= pc < 0x8000
                                  or 0xa000 <= pc < 0xe000):
                began = elapsed
                if last_pass is not None:
                    pass_gaps.append(began - last_pass)
                last_pass = began
            current = state()[0]
            if result["frames"]:
                control()
                image = screen().tobytes()
                repeated += image == last_image
                missed += current == last_count
                last_image, last_count = image, current
            if current != previous:
                assert current == previous + 1
                height = request(93, addr=0x15b, len=1)["data"][0]
                if last and height != old_height:
                    hill_cost.append(elapsed-last)
                old_height = height
                if last:
                    assert began is not None
                    active.append(elapsed - began)
                    intervals.append(elapsed - last)
                    if state()[2]:
                        turns.append(elapsed - last)
                last = elapsed
                began = None
                previous = current
    print(f"{(previous - start) * 3_000_000 / elapsed:.3f} fps; {samples} PC samples: "
          f"idle {polling / samples:.1%}, raster alignment {waiting / samples:.1%}")
    print(f"Road banks {road / samples:.1%}, stores {stores / samples:.1%}, "
          f"hill helpers {hills / samples:.1%}, cars/crest {drivers / samples:.1%}, IRQ {interrupts / samples:.1%}")
    print(f"Gates and props {scenery_samples / samples:.1%}, town {skyline_samples / samples:.1%}, "
          f"instruments {hud_samples / samples:.1%}")
    print(f"{len(hill_cost)} height changes: average completion gap {sum(hill_cost)/len(hill_cost):.0f}, "
          f"worst {max(hill_cost)} cycles")
    print(f"Sampled VRAM pass: longest {max(active)} cycles, "
          f"start intervals {min(pass_gaps)}..{max(pass_gaps)} cycles")
    print(f"Of 1200 refreshes: {missed} without a completion, {repeated} identical scanouts")
    print(f"Completion intervals (cycles, sampled): worst {max(intervals)}, "
          f"steering worst {max(turns)}, steering p95 {sorted(turns)[int(len(turns)*.95)]}")
    assert not repeated and previous - start >= 1120, (previous-start, repeated)
    if "--strict" in sys.argv:
        assert previous - start == 1200 and not missed and not repeated


def check(sock, stream):
    def request(cmd, **data):
        packet = msgpack.packb(dict(cmd=cmd, data=data))
        sock.sendall(struct.pack("<I", len(packet)) + packet)
        size, = struct.unpack("<I", stream.read(4))
        reply = msgpack.unpackb(stream.read(size), raw=False)
        assert reply["ok"], reply
        return reply.get("data")

    def run(frames, cycles=0):
        result = request(50, haltExit=True, maxFrames=frames, maxCycles=cycles)
        assert not result["halted"], result
        return result["cc"]

    def memory(addr, size):
        return bytes(request(93, addr=addr, len=size)["data"])

    def state():
        return struct.unpack("<HBbHbbBHB", memory(0x103, 12))

    def key(code, down):
        request(47, scancode=code, action=int(down))

    held = 0

    def control():
        nonlocal held
        velocity, fraction = struct.unpack("bB", memory(0x1ea, 2))
        aim = 8*state()[2]+fraction+velocity*(abs(velocity)-1)//2
        direction = RIGHT if aim > 7 else LEFT if aim < 0 else 0
        if direction != held:
            if held:
                key(held, False)
            if direction:
                key(direction, True)
            held = direction

    def screen():
        raw = request(-3)
        image = Image.frombytes("RGBA", (raw["width"], raw["height"]), raw["pixels"])
        return image.resize((256, 256), Image.Resampling.NEAREST)

    def center(z, offset, bend, t, phase):
        sweep = 64 - abs((2*(t%64) + (phase//4)%2) - 64)
        heading = min(60, round(1.2 * sweep))
        if t >= 64:
            heading = -heading
        assert bend == -round(heading / 6)
        pan = (offset + (2 if offset >= 0 else 1)) // 4
        return 128 + ((64 - z) * heading * 4 + pan * 4 * z + bend * z * (65 - z) // 2) // 256

    def road_depth(y, t, phase):
        if y >= 40:
            return y
        t = (t - (phase % 8 < 4)) % 128
        dip = max(0, (min(t - 72, 128 - t) - 3 * abs(y - 20) // 2) // 4)
        ridge = max(0, min(y//2, (9*(min(t, 96-t)+hill(t))-6*y)//13))
        return y - ridge - dip

    def projected(offset, bend, phase, t):
        for y in range(-hill((t - (phase%8 < 4)) % 128), 64):
            z = road_depth(y, t, phase)
            mid = center(z, offset, bend, t, phase)
            distance = t*8 + phase%8
            count = (4, 3, 2, 3)[((distance-81-PAINT[z])//256) % 4]
            row = rows[count][z * 8 + (((PAINT[z] - phase) & 8) >> 1) + ((mid & 6) >> 1)]
            start = 256 - (mid & ~7)
            yield row.crop((start, 0, start + 256, 1)).tobytes()

    shifts = set()
    visible_types = set()
    sizes = set()
    flying = set()
    simultaneous = False
    seen = set()

    def hill(t):
        return round(11 * (math.cos(math.pi * min(t, 96) / 48) - 1))

    def player_x(offset):
        return 108 - 2 * round(54 * offset / 40)

    def overlay(offset, bend, phase, player, t):
        nonlocal simultaneous
        drop = -hill((t - (phase%8 < 4)) % 128)
        assert phase // 8 == t % 32
        hit, _, shift, gate, scene = memory(0x1c0, 5)
        heading = center(0, offset, bend, t, phase) - 128
        assert abs((shift + 128) % 256 - 128 - 4*round(heading/10)) <= 12, (t, shift, heading)
        assert scene in (t, (t-1)%128), (scene, t)
        assert gate == (1 if scene < 5 else 2 if scene >= 122 else 0)
        image = Image.new("L", (256, 190))
        if gate:
            image.paste(gates[gate], (72, 78))
        for sprite, left, bottom in scene_props(scene):
            image.paste(props[sprite], (left, bottom-15))
        if 6 <= t < 121 and not 65 <= t <= 78:
            kind, age, left, bottom = furniture(t)
            sprite = furnishings[kind][age]
            image.paste(sprite, (left, bottom-31), sprite.point(lambda p: 255 if p else 0))
        if 66 <= t < 78:
            image.paste(roof, (0, 78))
        flag = memory(0x207, 1)[0]
        if flag != 255:
            image.paste(starters[flag], (40, 86))
        smoke, spin = memory(0x1f2, 2)
        head = memory(head_addr, 1)[0]
        if head:
            for col in (head, head+4):
                for dy, line in enumerate((24, 60, 20, 40, 84, 42, 85, 170, 85, 170)):
                    for j in range(8):
                        if line & (128 >> j):
                            image.putpixel(((col-160)*8+j, 161-dy), 1)
        actors = list(struct.iter_unpack("6B", memory(display_addr, 24)))
        simultaneous |= all(a[1] for a in actors[:3])
        traffic = sorted(actors[1::-1], key=lambda a: a[0], reverse=True)
        for low, column, pose, kind, cx, signal in traffic+actors[2:]:
            if not column:
                continue
            x = (column-160)*8
            if kind < 8:
                car = fleet[kind][pose//4]
                x += (pose%4)*2
                assert x+car.width//2 == cx
                y = 129-low
                ground = road_depth(y, t, phase)
                lane = (center(ground, offset, bend, t, phase) & ~1)
                assert abs(cx-lane) <= pitches[ground]/2+1, (kind, cx, lane, ground)
                if kind >= 6:
                    gap = 120-phase
                    assert PAINT[ground] <= PAINT[55]-gap
                    if y < 55:
                        assert PAINT[road_depth(y+1, t, phase)] > PAINT[55]-gap
                visible_types.add(kind)
                sizes.add(pose//4)
            elif kind == 8:
                car = effects[pose]
            else:
                car = debris[pose]
                flying.add((kind, pose))
            image.paste(car, (x, 256-low-car.height), car.point(lambda p: 255 if p else 0))
            if signal and kind < 8:
                for j in range(2, 6):
                    pt = ((column-160)*8+j, 253-low)
                    image.putpixel(pt, image.getpixel(pt) | 2)
        if spin:
            hero = rotation[spin-1]
            x = (memory(0x1f8, 1)[0]-192)*8
            assert abs(x-player_x(offset)) <= 12
            image.paste(hero, (x, 162))
        else:
            hero = sprites[player - 18 if player >= 25 else player]
            x = player_x(offset)
            image.paste(hero, (x, 162), hero.point(lambda p: 255 if p else 0))
            damage = memory(0x1f6, 1)[0]
            if damage:
                for j, py in ((3, 167), (4, 167), (4, 166), (5, 166)):
                    pt = ((x & ~7)+16+j, py)
                    image.putpixel(pt, image.getpixel(pt) & 2)
            if damage >= 2:
                for j in range(2, 6):
                    pt = ((x & ~7)+16+j, 176)
                    image.putpixel(pt, image.getpixel(pt) | 2)
        if smoke:
            trail = dust(smoke-1).resize((40, 6), Image.Resampling.NEAREST)
            image.paste(trail.point(lambda p: int(p != 16)), (x & ~7, 184))
            if spin:
                for dx in (3, 35):
                    image.paste(3, (x+dx, 184, x+dx+3, 190))
        seen.add(player)
        shifts.add(shift)
        sky = Image.new("1", (256, 36+drop))
        sky.paste(sky_mask.crop((0, 0, 256, 16)))
        sky.paste(ImageChops.offset(sky_mask.crop((0, 20, 256, 36)), shift, 0), (0, 20+drop))
        return image, sky

    widths = {}
    route = list(circuit())
    face = dashboard()
    marks = set()

    def verify_panel(vram):
        speed, lap, seconds, player, first, second = struct.unpack("<BBHBBB", memory(0x1df, 7))
        assert 0 <= speed <= 112 and 1 <= lap <= 99
        marks.add((player, first, second))
        expected = face.copy()
        for i in range(memory(0x1f6, 1)[0]):
            expected.paste(2, (56+i*6, 10, 60+i*6, 15))
        text(expected, 17, 20, f"{speed*2:03}", 2)
        text(expected, 81, 20, str(1+speed//24 if speed else 0), 1)
        text(expected, 129, 8, f"{lap:02}", 1)
        rank, best = memory(0x20e, 2)
        text(expected, 145, 20, str(rank), 1)
        if best != 255:
            text(expected, 193, 6, f"{best:02}", 1)
        text(expected, 113, 40, f"{seconds:03}", 1)
        for i in range(speed%24//3):
            expected.paste(2, (25+8*i, 47, 31+8*i, 53))
        for step, bit in ((first, 2), (second, 2), (player, 1)):
            x, y = route[step//2]
            x -= int(x%8 == 7)
            for px in (x, x+1):
                for py in (y, y+1):
                    expected.putpixel((px, py), expected.getpixel((px, py)) & ~bit)
        for base, bit in ((8192, 2), (16384, 1)):
            data = expected.point(lambda v: 255 if v & bit else 0, "1").tobytes()
            for column in range(32):
                addr = base + column*256
                assert vram[addr:addr+64] == data[column::32][::-1], (column, bit, speed, lap, seconds)

    def verify(previous=None):
        start = state()[0]
        elapsed = 0
        while state()[0] == start:
            elapsed += run(0, 400)
            assert elapsed < 300000, state()
        _, _, _, _, offset, bend, phase, _, _ = state()
        t, height, limit = struct.unpack("<BbB", memory(0x15a, 3))
        assert height == hill((t - (phase%8 < 4)) % 128) and limit == 130+height, (t, height, limit)
        image, sky = overlay(offset, bend, phase, memory(0x160, 1)[0], t)
        layer = image.crop((0, 126, 256, 190)).tobytes()
        vram = memory(0x8000, 32768)
        verify_panel(vram)
        for base, mask in ((0, sky), (8192, image.point(lambda p: 255 if p & 2 else 0, "1")),
                           (16384, image.point(lambda p: 255 if p & 1 else 0, "1"))):
            band = mask if not base else mask.crop((0, 78, 256, 126-height))
            data = band.tobytes()
            for column in range(32):
                addr = base + 256*column + limit
                assert vram[addr:addr+band.height] == data[column::32][::-1], (t, base, column)
        if previous is not None and AUDIT:
            assert state()[0] == previous[0] + 1
            changed = sum(a != (b if low < previous[2] else 0)
                          for base in (0, 24576) for x in range(32)
                          for start in (base + 256*x + 66,)
                          for low, (a, b) in enumerate(zip(vram[start:start+limit-66],
                                                          previous[1][start:start+limit-66]), 66))
            stores = int.from_bytes(memory(0x10f, 2), "little")
            assert stores == changed, (state(), stores, changed)
            writes.append(stores)
        for z, row in enumerate(projected(offset, bend, phase, t), -height):
            for x, expected in enumerate(row):
                addr = (x // 8) * 256 + 129 - z
                mask = 128 >> (x % 8)
                actual = (8 if vram[addr] & mask else 0) | (4 if vram[addr + 24576] & mask else 0)
                assert actual == expected, (state(), x, z, actual, expected)
                car = (2 if vram[addr + 8192] & mask else 0) | (1 if vram[addr + 16384] & mask else 0)
                assert car == layer[z * 256 + x], (state(), x, z, car, layer[z * 256 + x])
            # Count painted dividers inside the verified asphalt, excluding curbs.
            if z == 40 and t in (13, 45, 109):
                asphalt = row.strip(b"\x00\x04\x0c")
                dividers = len(re.findall(b"\x0c+", asphalt))
                if dividers:
                    count = {13: 3, 45: 4, 109: 2}[t]
                    assert dividers == count - 1, (t, dividers)
                    widths[count] = len(asphalt)
        return state()[0], vram, limit

    def boot():
        request(2)
        for arrow in (UP, LEFT, RIGHT, DOWN):
            key(arrow, False)
        key(0x70, True)
        key(0x71, True)
        request(5)
        request(50, haltExit=False, maxFrames=220, maxCycles=0)
        rom = (BUILD / "road.rom").read_bytes()
        assert memory(0x100, len(rom)) == rom, "firmware boot failed"
        key(0x70, False)
        key(0x71, False)
        request(6)
        for _ in range(200):
            run(10)
            if state()[0]:
                return
        raise AssertionError(("boot timed out", state()))

    def verify_banks():
        rom = (BUILD / "road.rom").read_bytes()
        assert memory(0x208100, len(rom)) == rom
        assert memory(0x9e000, 4096) == (BUILD / "PANEL.BIN").read_bytes()
        for i in range(23):
            data = (BUILD / f"EXT{chr(65+i)}.BIN").read_bytes()
            assert len(data) == 8192 and memory(0x98000+65536*i, 8192) == data, i
        drivers = (BUILD / "DRIVERS.BIN").read_bytes()
        assert memory(0x68000, len(drivers)) == drivers
        for shift in (2, 4, 6):
            data = (BUILD / f"SHIFT{shift}.BIN").read_bytes()
            assert memory((5 + shift // 2) * 65536 + 0xe000, len(data)) == data
        for i in range(12):
            bank = i // 2 if i < 10 else i - 4
            data = (BUILD / f"HILL{i}.BIN").read_bytes()
            base = 0xe000 if i < 10 and i % 2 else 0x8000
            assert memory((bank + 1) * 65536 + base, len(data)) == data, i
        for bank in range(8):
            code = (BUILD / f"PATCH{bank}.BIN").read_bytes()
            assert memory(0x1a000 + bank * 65536, len(code)) == code, bank

    boot()
    sprites = list(cars())
    fleet = art.models(vehicles(), hazards())
    props = list(scenery())
    effects = list(blasts())
    gates = [None, race_gate(False), race_gate(True)]
    sky_mask = skyline()
    roof = art.tunnel()
    starters = [art.marshal(i) for i in range(8)]
    furnishings = [[art.roadside_model(k, a) for a in range(6)] for k in range(3)]
    debris = list(art.effects())
    rotation = spins()
    listing = (BUILD / "road.lst").read_text()
    display_addr = int(re.search(r"displayed:\s*\n.*\n([0-9A-F]{4}) ", listing)[1], 16)
    head_addr = int(re.search(r"^([0-9A-F]{4}) .* head_column:", listing, re.M)[1], 16)
    verify_banks()
    rows = {n: list(road_rows(n)) for n in (2, 3, 4)}
    pitches = []
    for z in range(64):
        # A continuing lane must have identical asphalt and dividers on
        # both sides of a junction, in either direction of travel.
        pitch = rows[2][z*8].tobytes().count(8) // 2
        pitches.append(pitch)
        for n in (2, 3):
            for pose in range(8):
                line = rows[n][z*8+pose].tobytes()
                wider = rows[n+1][z*8+pose].tobytes()
                left, right = line.index(8), line.rindex(8)+1
                assert right-left == n*pitch
                # A new divider straddles the former curb.
                margin = (1 + z//11 + 1)//2
                assert line[left+margin:right-margin] == wider[left+margin:right-margin], (n, z, pose)
    writes = []
    verify()
    assert state()[1] == 0
    run(2)
    initial = screen()
    initial.save(BUILD / "road.png")
    sky = initial.crop((0, 90, 40, 126)).convert("RGB")
    palette = sky.getcolors()
    assert palette and len(palette) == 2, palette
    blue, white = sorted(color for _, color in palette)
    assert blue[2] > blue[1] > blue[0] and white == (224, 224, 192), (blue, white)
    assert sky == Image.composite(Image.new("RGB", sky.size, white),
                                  Image.new("RGB", sky.size, blue), sky_mask.crop((0, 0, 40, 36)))
    key(UP, True)
    poses = set()
    grid = []
    for _ in range(18):
        run(8)
        poses.add(memory(0x207, 1)[0])
        assert state()[1] == state()[3] == 0
        if len(poses) > len(grid):
            grid.append(screen())
    assert poses == set(range(8))
    assert {4, 5} <= visible_types
    run(86)
    for _ in range(70):
        verify()
    assert state()[1] == 112, state()
    run(1)
    if "--profile" in sys.argv:
        profile(request, control, state, screen)
        assert memory(0x201, 1)[0] == 2
        return
    def montage(name, images, columns):
        result = Image.new("RGB", (256*columns, 256*((len(images)+columns-1)//columns)))
        for i, frame in enumerate(images):
            result.paste(frame, (256*(i%columns), 256*(i//columns)))
        result.resize((2*result.width, 2*result.height), Image.Resampling.NEAREST).save(BUILD / name)

    montage("grid.png", grid, 4)
    previous = verify()
    lights = {}
    ranks = set()
    signal = merge = False
    for _ in range(1750):
        control()
        previous = verify(previous)
        race = memory(0x200, 20)
        ranks.add(race[4])
        signal |= race[17] != 0
        merge |= 0 < race[16] < 16
        t = memory(0x15a, 1)[0]
        if race[6] not in lights and t in (20, 69, 89):
            lights[race[6]] = screen()
        if race[1] == 3:
            break
    assert race[1] == 3 and race[4] == 1 and 10 <= race[5] <= 13, race
    assert ranks == {1, 2, 3} and signal and merge
    assert sizes == set(range(7)) and visible_types == set(range(8)), (sizes, visible_types)
    assert simultaneous and len(lights) == 4 and len(marks) > 100, (simultaneous, lights.keys(), len(marks))
    run(20)
    assert memory(0x213, 1)[0] == 1 and memory(0x1d6, 1)[0] == 3
    assert request(31)["bytes"][0x14:0x16] == bytes((8, 10))
    assert len({im.getpixel((16, 30)) for im in lights.values()}) == 4
    montage("race.png", [grid[0], lights[0], lights[1], lights[3], lights[2], screen()], 3)
    verify_banks()
    if AUDIT:
        print(f"{len(writes)} exact road deltas; {sum(writes)/len(writes):.1f} stores/frame, "
              f"{min(writes)}..{max(writes)}")
        return

    def retry():
        nonlocal held
        if held:
            key(held, False)
            held = 0
        key(UP, False)
        key(DOWN, True)
        run(12)
        key(DOWN, False)
        run(100)
        assert state()[0] and memory(0x200, 7) == bytes((150, 0, 1, 1, 3, 255, 0))
        assert not memory(0x1e6, 1)[0] and not state()[3]
        verify_banks()

    retry()
    key(UP, True)
    run(150)
    crashes = {}
    damage = set()
    spin = set()
    noise = False
    for _ in range(580):
        verify()
        hits, impact = memory(0x1e6, 2)
        damage.add(hits)
        if impact:
            spin.add(memory(0x1f3, 1)[0])
            noise |= request(31)["bytes"][0x14:0x16] == bytes((14, 10))
            blast = memory(0x1c0, 1)[0]
            if blast not in crashes and blast:
                crashes[blast] = screen()
        if hits == 3 and not impact:
            break
    assert damage == {0, 1, 2, 3} and noise and set(range(1, 6)) <= spin
    assert len(crashes) == 4 and any(kind == 9 for kind, pose in flying)
    assert {(10, i) for i in range(8, 12)} <= flying, flying
    assert state()[1] == 0 and memory(0x201, 1)[0] == 4
    run(12)
    montage("crash.png", [*crashes.values(), screen()], 5)
    retry()
    key(UP, True)
    run(1)
    key(UP, False)
    run(150)
    start = struct.unpack("<HH", memory(0x20a, 4))
    run(50)
    assert state()[1] == state()[3] == 0
    assert struct.unpack("<HH", memory(0x20a, 4)) == (start[0]+50*44, start[1]+50*62)
    assert memory(0x1d7, 1)[0] == 1
    run(150)
    assert memory(0x202, 2) == bytes((1, 1))
    assert struct.unpack("<HH", memory(0x1da, 4)) == (256+201*84, 640+201*96)
    assert state()[3] == 0
    key(UP, True)
    key(LEFT, True)
    run(150)
    assert state()[4] == 40 and state()[1] == 48 and memory(0x1e9, 1)[0]
    assert memory(0x1f2, 1)[0]
    verify()
    run(210)
    assert state()[1] == 112 and not memory(0x1e9, 1)[0]
    key(LEFT, False)
    key(RIGHT, True)
    run(4)
    assert state()[2] == 40
    run(170)
    assert state()[4] == -40, state()
    verify()
    verify_banks()
    print("Three laps, passing, lighting, AY ports, three impacts, retry and parked traffic passed.")


with socket.socket() as reservation:
    reservation.bind(("127.0.0.1", 0))
    port = reservation.getsockname()[1]
with subprocess.Popen([
    TOOLS / "v6emul/v6emul.exe", "--serve", "--tcp-port", str(port),
    "--boot-rom", TOOLS / "devector/boot/boots.bin", "--fdd", BUILD / "road.fdd",
    "--frame-mode", "borderless"
]) as emulator:
    try:
        for attempt in range(50):
            try:
                connection = socket.create_connection(("127.0.0.1", port), timeout=20)
                break
            except ConnectionRefusedError:
                if emulator.poll() is not None or attempt == 49:
                    raise
                time.sleep(0.05)
        with connection, connection.makefile("rb") as stream:
            check(connection, stream)
    finally:
        emulator.terminate()
