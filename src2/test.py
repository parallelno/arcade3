"""Drive the banked road and two-plane cars, checking VRAM and scanout."""
import math
import random
import re
import socket
import struct
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path

import msgpack
from PIL import Image, ImageChops
from bake import (blasts, cars, circuit, dashboard, hazards, race_gate, road_rows, scene_props,
                  scenery, skyline, spins, vehicles)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from race import PAINT, dust, text

AUDIT = "--audit" in sys.argv
BUILD = Path("build/audit" if AUDIT else "build")
TOOLS = Path("tools/local")
LEFT, UP, RIGHT, DOWN = range(0x25, 0x29)


def profile(request, key, state, screen):
    listing = (BUILD / "road.lst").read_text()

    def address(label):
        match = re.search(rf"\b{label}:\s*\n(?:[^\n]*\n)*?^([0-9A-F]{{4}}) ", listing, re.M)
        assert match, label
        return int(match[1], 16)

    idle, frame, cars, wait, commit, irq = map(
        address, ("road_idle", "frame", "draw_cars", "await_horizon", "commit_cars", "irq"))
    foreground, ready = map(address, ("wait_foreground", "foreground_ready"))
    turning, prepare, morph = map(address, ("turning", "load_profile", "morph"))
    car_helpers = address("traffic_column")
    decor, town, panel, lanes = map(address, ("decorate", "panorama", "instruments", "morph"))
    prop_table, unpack = map(address, ("prop_table", "read_profile"))
    erase = address("erase_size")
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
    for i, direction in enumerate((LEFT, RIGHT) * 3):
        key(direction, True)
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
                    if refresh <= (80 if i else 40):
                        turns.append(elapsed - last)
                last = elapsed
                began = None
                previous = current
        key(direction, False)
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
    if not AUDIT:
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
    seen = set()

    def hill(t):
        return round(11 * (math.cos(math.pi * min(t, 96) / 48) - 1))

    def player_x(offset):
        return 108 - 2 * round(54 * offset / 40)

    @lru_cache(None)
    def stores(kind, size, shift):
        car = (fleet+obstacles)[kind][size] if kind < 6 else effects[size]
        padded = Image.new("L", (car.width+8, car.height))
        padded.paste(car, (shift, 0))
        mask = Image.new("L", padded.size)
        for bit in (1, 2):
            plane = padded.point(lambda p: 255 if p & bit else 0, "1")
            for i, byte in enumerate(plane.tobytes()):
                if byte:
                    y, x = divmod(i, padded.width//8)
                    mask.paste(bit | mask.getpixel((8*x, y)), (8*x, y, 8*x+8, y+1))
        return padded, mask.point(lambda p: 3-p)

    def overlay(offset, bend, phase, player, t):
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
        smoke, spin, index, hazard, damage, _, _, consumed, col, _, taken = memory(0x1f2, 11)
        assert hazard == (1 + (t//32)%2 if 32 <= phase < 64 else 0)
        for slot in (1, 0):
            vehicle = (index//32 + slot) % 4
            progress = index % 32
            if slot and hazard:
                vehicle = hazard-1
                progress = phase-32
            if slot and not hazard:
                y = drop+5+progress//4
                traffic = 3
            else:
                y = drop+12+round((43-drop)*(progress/31)**1.55)
                traffic = 4 + (y-drop >= 18) + (y-drop >= 30)
            car = (obstacles if slot and hazard else fleet)[vehicle][traffic-3]
            ground = road_depth(y, t, phase)
            mid = center(ground, offset, bend, t, phase) & ~1
            x = mid + (2 if vehicle & 1 else -2) * round(pitches[ground]/4) - car.width//2
            if slot and taken:
                continue
            if hit and not slot:
                car = effects[hit-1]
                x = (col-160)*8
                y = max(drop+21, 35)
            elif not slot and consumed == index & 224:
                continue
            kind = 6 if hit and not slot else vehicle+4 if slot and hazard else vehicle
            padded, mask = stores(kind, hit-1 if kind == 6 else traffic-3, x%8)
            left, top = x & ~7, 127+y-car.height
            under = image.crop((left, top, left+padded.width, top+padded.height))
            image.paste(Image.frombytes("L", padded.size, bytes(
                (a & b) | c for a, b, c in zip(under.tobytes(), mask.tobytes(), padded.tobytes())
            )), (left, top))
            seen.add(traffic)
            if not slot and car.width >= 24:
                visible_types.add(vehicle)
        if spin:
            hero = rotation[spin-1]
            x = (memory(0x1f8, 1)[0]-192)*8
            assert abs(x-player_x(offset)) <= 12
            image.paste(hero, (x, 162))
        else:
            hero = sprites[player - 18 if player >= 25 else player]
            x = player_x(offset)
            image.paste(hero, (x, 162), hero.point(lambda p: 255 if p else 0))
        if smoke:
            trail = dust(smoke-1).resize((40, 6), Image.Resampling.NEAREST)
            image.paste(trail.point(lambda p: int(p != 16)), (x & ~7, 184))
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

    boot()
    def verify_banks():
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

    sprites = list(cars())
    fleet = list(vehicles())
    props = list(scenery())
    effects = list(blasts())
    gates = [None, race_gate(False), race_gate(True)]
    sky_mask = skyline()
    obstacles = list(hazards())
    rotation = spins()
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
    sky = initial.crop((0, 90, 72, 126)).convert("RGB")
    palette = sky.getcolors()
    assert palette and len(palette) == 2, palette
    blue, white = sorted(color for _, color in palette)
    assert blue[2] > blue[1] > blue[0] and white == (224, 224, 192), (blue, white)
    assert sky == Image.composite(Image.new("RGB", sky.size, white),
                                  Image.new("RGB", sky.size, blue), sky_mask.crop((0, 0, 72, 36)))
    key(UP, True)
    run(150)
    assert state()[1] == 112, state()
    run(1)
    if "--profile" in sys.argv:
        profile(request, key, state, screen)
        return
    start = state()[0]
    cycles = 0
    steering = 0
    for i, direction in enumerate((LEFT, RIGHT, LEFT, RIGHT, LEFT, RIGHT)):
        key(direction, True)
        before = state()[0]
        moving = 40 if i == 0 else 80
        cycles += run(moving)
        steering += state()[0] - before
        cycles += run(200 - moving)
        key(direction, False)
        assert state()[2] == (40 if direction == LEFT else -40), state()
    count = state()[0] - start
    assert state()[7], "post-beam window never exercised"
    if not AUDIT:
        print(f"{count} renders / {cycles} cycles = {count * 3_000_000 / cycles:.3f} fps, "
              f"{cycles / count:.0f} cycles/render; steering {steering * 3_000_000 / (440 * 59904):.3f} fps")
    boot()
    key(UP, True)
    run(150)
    previous_frame = verify()
    # Cover a complete 128-step profile including both signs of relief.
    visited = set()
    lap = memory(0x1e0, 1)[0]
    restarted = False
    for _ in range(620):
        previous_frame = verify(previous_frame)
        t = memory(0x15a, 1)[0]
        visited.add(t)
        number, timer, player, first, second = struct.unpack("<BHBBB", memory(0x1e0, 6))
        if number != lap:
            assert number == lap + 1 and timer == 0 and max(player, first, second) < 8
            restarted = True
            lap = number
    assert restarted
    assert visited == set(range(128)), visited
    assert any(player > second > first > 0 for player, first, second in marks)
    assert widths[2] < widths[3] < widths[4], widths
    assert visible_types == set(range(4)), visible_types
    # White is shared with the stripes. Red and black identify car-only pixels.
    colors = {0: 3, 32: 2, 224: 1}
    samples = []
    poses = []
    previous = -1
    captures = {}
    capture_steps = (32, 48, 80, 96)
    traffic_steps = (109, 13, 45, 93, 125, 29)
    junction_steps = (118, 22, 54, 86)
    horizons = set()
    roofs = {ImageChops.offset(sky_mask.crop((0, 20, 256, 29)), dx, 0).tobytes()
             for dx in range(-24, 25, 4)}
    vanishing_points = set()
    car_box = (104, 159, 152, 187)
    turns = {0: initial.crop(car_box)}
    for step in range(630):
        if step in (0, 12, 32):
            key(LEFT, step == 0)
            key(RIGHT, step == 12)
        while True:
            result = request(50, haltExit=True, maxFrames=1, maxCycles=12000)
            assert not result["halted"], result
            current = state()
            if current[0] != previous:
                t = memory(0x15a, 1)[0]
                player = memory(0x160, 1)[0]
                layer, sky = overlay(*current[4:7], player, t)
                displayed = Image.new("L", (256, 74), 3)
                displayed.paste(layer, (0, -121))
                displayed.paste(3, (0, 69, 256, 74))
                poses.append(displayed.tobytes())
                previous = current[0]
            if result["frames"]:
                break
        scan = screen()
        if step in (5, 11, 17, 23):
            side = 1 if step < 12 else 2
            assert player == (side if step % 12 == 5 else 24 + side), (step, player)
            x = min(208, max(0, player_x(current[4]) - 4))
            turns[player] = scan.crop((x, 159, x + 48, 187))
        horizon = next(y for y in range(126, 149) if scan.getpixel((0, y))[:3] not in (blue, white))
        horizons.add(horizon)
        # The top nine town rows are clear of shoulder props.
        if 6 <= t < 121:
            band = scan.crop((0, horizon-16, 256, horizon-7)).getchannel("R")
            assert band.point(lambda r: 255 if r == white[0] else 0, "1").tobytes() in roofs, (step, t)
        grass = scan.getpixel((0, horizon))
        road = [x for x in range(256) if scan.getpixel((x, horizon)) != grass]
        vanishing_points.add((road[0] + road[-1] + 1) // 2)
        assert scan.crop((0, 0, 256, 78)).convert("RGB").getcolors() == [(256 * 78, blue)]
        assert scan.crop((0, 90, 72, 106)) == initial.crop((0, 90, 72, 106))
        assert all(scan.getpixel((x, 189))[:3] != (0, 0, 0) for x in range(256))
        assert not scan.crop((0, 190, 256, 192)).convert("RGB").getbbox()
        image = scan.crop((0, 121, 256, 192))
        if t in capture_steps or t in traffic_steps or t in junction_steps:
            captures[t] = scan
        samples.append((len(poses) - 1, bytes(colors[g] if r in (0, 224) else 0
                                            for r, g, _, _ in image.get_flattened_data())))
    assert horizons == set(range(126, 149)), horizons
    assert {0, 24, 232} <= shifts, shifts
    assert min(vanishing_points) <= 70 and max(vanishing_points) >= 160, vanishing_points
    for i, (index, pixels) in enumerate(samples[4:-4], 4):
        assert any(all(a == b or (a == 1 and not b) for a, b in zip(pixels, pose))
                   for pose in poses[max(0, index - 2):index + 3]), ("mixed car scanout", i)
    preview = Image.new("RGB", (512, 390))
    poses_strip = Image.new("RGB", (240, 28))
    for i, pose in enumerate((25, 1, 0, 2, 26)):
        poses_strip.paste(turns[pose], (48 * i, 0))
    poses_strip.resize((960, 112), Image.Resampling.NEAREST).save(BUILD / "turns.png")
    for i, t in enumerate(capture_steps):
        preview.paste(captures[t], (256 * (i % 2), 195 * (i // 2)))
    preview.resize((1024, 780), Image.Resampling.NEAREST).save(BUILD / "hills.png")
    preview = Image.new("RGB", (512, 512))
    for i, shot in enumerate((initial, captures[13], captures[45], captures[125])):
        preview.paste(shot, (256*(i%2), 256*(i//2)))
    preview.resize((1024, 1024), Image.Resampling.NEAREST).save(BUILD / "race.png")
    traffic_strip = Image.new("RGB", (768, 216))
    for i, t in enumerate(traffic_steps):
        traffic_strip.paste(captures[t].crop((0, 84, 256, 192)), (256*(i%3), 108*(i//3)))
    traffic_strip.resize((1536, 432), Image.Resampling.NEAREST).save(BUILD / "traffic.png")
    junctions = Image.new("RGB", (512, 216))
    for i, t in enumerate(junction_steps):
        junctions.paste(captures[t].crop((0, 84, 256, 192)), (256*(i%2), 108*(i//2)))
    junctions.resize((1024, 432), Image.Resampling.NEAREST).save(BUILD / "junctions.png")
    key(LEFT, False)
    key(RIGHT, True)
    previous_frame = verify()
    for _ in range(48):
        previous_frame = verify(previous_frame)
    if AUDIT:
        print(f"{len(writes)} frames: {sum(writes) / len(writes):.1f} road stores/frame, "
              f"range {min(writes)}..{max(writes)}, no redundant writes")
    key(RIGHT, False)
    offroad = Image.new("RGB", (512, 195))
    for direction, limit, left in ((LEFT, 40, 0), (RIGHT, -40, 216)):
        key(direction, True)
        for _ in range(1400):
            run(1)
            # At the fixed foreground depth a four-lane highway spans
            # the screen. Check both grass verges on the two-lane section.
            if state()[4] == limit and memory(0x15a, 1)[0] == 109:
                break
        else:
            raise AssertionError(("edge not reached", state()))
        key(direction, False)
        run(10)
        _, vram, _ = verify()
        assert state()[4] == limit and memory(0x160, 1)[0] == 0
        assert state()[1] == 48 and memory(0x1e9, 1)[0] and memory(0x1f2, 1)[0]
        scan = screen()
        on_grass = 0
        for y in range(162, 184):
            for x in range(left, left + 40):
                if sprites[0].getpixel((x - left, y - 162)) != 2:
                    continue
                assert scan.getpixel((x, y))[:2] == (224, 32), (direction, x, y)
                addr = (x // 8) * 256 + 255 - y
                if not (vram[addr] | vram[24576 + addr]) & (128 >> (x % 8)):
                    on_grass += 1
        assert on_grass > 100, (direction, on_grass)
        offroad.paste(scan.crop((0, 0, 256, 195)), (0 if direction == LEFT else 256, 0))
    offroad.resize((1024, 390), Image.Resampling.NEAREST).save(BUILD / "offroad.png")
    boot()
    # A faster rider comes from behind, passes the parked player and recedes.
    run(40)
    verify()
    examples = {"rider": screen()}
    assert memory(0x1f4, 1)[0] // 32 % 4 == 3
    bottom = memory(0x156, 1)[0]
    run(55)
    verify()
    assert memory(0x156, 1)[0] > bottom and state()[1:4] == (0, 0, 0)
    crash = Image.new("RGB", (512, 208))
    listing = (BUILD / "road.lst").read_text()
    far = re.search(r"^([0-9A-F]{4}) .* far_car:", listing, re.M)
    assert far
    far_addr = int(far[1], 16)
    for direction in (LEFT, RIGHT):
        boot()
        key(UP, True)
        key(direction, True)
        run(16)
        if direction == LEFT:
            verify()
            assert memory(0x1f2, 1)[0] and 0 < state()[2] < 10
            examples["launch"] = screen()
            run(6)
        else:
            run(7)
        before = state()[2]
        key(direction, False)
        run(10)
        assert abs(state()[2]) > abs(before), "no steering momentum"
        hits = []
        stages = []
        angles = set()
        flying = set()
        for _ in range(700):
            speed = state()[1]
            run(1)
            damage, effect = memory(0x1e6, 2)
            smoke, spin, _, prop = memory(0x1f2, 4)
            if prop and not effect and 55 <= memory(0x10b, 1)[0] < 60:
                examples[prop] = screen()
            if damage > len(hits):
                assert damage == len(hits)+1
                hits.append(effect)
                if damage == 3:
                    assert state()[1] == 0
                elif effect == 1:
                    assert 8 <= speed-state()[1] <= 11
                elif effect == 2:
                    assert state()[1] <= speed//4+1
            if spin:
                assert smoke
                angles.add(spin)
                if effect == 1:
                    flying.add(memory(far_addr, 2))
                    if spin == 3 and damage < 3:
                        examples["flight"] = screen()
            if damage == 3:
                assert state()[1] == 0
                stage = memory(0x1c0, 1)[0]
                if stage:
                    if stage not in stages:
                        stages.append(stage)
                    crash.paste(screen().crop((0, 86, 256, 190)),
                                (256*((stage-1)%2), 104*((stage-1)//2)))
                if not effect:
                    break
        assert angles == set(range(1, 6)), angles
        if direction == LEFT:
            assert hits == [1, 3, 1] and len(flying) > 4, hits
            assert len({column for _, column in flying}) >= 4
            assert max(y for y, _ in flying) - min(y for y, _ in flying) >= 10
        else:
            assert hits == [3, 2, 3] and stages == [1, 2, 3, 4], (hits, stages)
        stopped = state()[3]
        run(25)
        verify()
        assert state()[3] == stopped and not memory(0x1c0, 1)[0]
        assert memory(0x1df, 1) == b"\0" and memory(0x1f6, 1)[0] == 3
        examples["over"] = screen()
        key(DOWN, True)
        run(3)
        key(DOWN, False)
        run(10)
        assert not memory(0x1e6, 1)[0] and state()[1] > 0
    crash.resize((1024, 416), Image.Resampling.NEAREST).save(BUILD / "crash.png")
    gallery = Image.new("RGB", (768, 360))
    for i, name in enumerate(("launch", "rider", 1, 2, "flight", "over")):
        gallery.paste(examples[name].crop((0, 40, 256, 220)), (256*(i%3), 180*(i//3)))
    gallery.resize((1536, 720), Image.Resampling.NEAREST).save(BUILD / "gameplay.png")
    verify_banks()
    assert seen == set(range(7)) | {25, 26}, seen
    print("Road pixels, car poses, PIT-protected scanout and arrow controls passed.", state())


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
