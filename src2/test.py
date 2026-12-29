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
from PIL import Image
from bake import cars, skyline

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from race import PAINT, road_rows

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
    car_helpers = address("stationary_traffic")
    rng = random.Random(8080)
    samples = waiting = polling = elapsed = last = 0
    start = previous = state()[0]
    intervals = []
    turns = []
    active = []
    began = last_pass = None
    pass_gaps = []
    drivers = interrupts = road = stores = hills = 0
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
            drivers += (cars <= pc < wait or commit <= pc < irq or car_helpers <= pc < prepare
                        or 0x8000 <= pc < 0xa000 or pc >= 0xe000)
            interrupts += irq <= pc < 0x2000 or pc < 0x100 or turning <= pc < car_helpers
            road += 0xa000 <= pc < 0xe000
            stores += 0x2000 <= pc < turning
            hills += prepare <= pc < 0x8000
            if began is None and (0x2000 <= pc < turning or morph <= pc < 0x8000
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
        sweep = 64 - abs((phase // 2) - 64)
        heading = min(60, round(1.2 * sweep))
        if t >= 64:
            heading = -heading
        assert bend == -round(heading / 6)
        pan = (offset + (offset >= 0)) // 2
        return 128 + ((64 - z) * heading * 4 + pan * 4 * z + bend * z * (65 - z) // 2) // 256

    def road_depth(y, t, phase):
        if y >= 40:
            return y
        t = (t - (phase % 4 < 2)) % 128
        ridge = max(0, (min(t, 96 - t) - 2 * y) // 4)
        dip = max(0, (min(t - 72, 128 - t) - 3 * abs(y - 20) // 2) // 4)
        return y + ridge - dip

    def projected(offset, bend, phase, t):
        for y in range(64):
            z = road_depth(y, t, phase)
            mid = center(z, offset, bend, t, phase)
            row = rows[z * 8 + (((PAINT[z] - phase) & 8) >> 1) + ((mid & 6) >> 1)]
            start = 256 - (mid & ~7)
            yield row.crop((start, 0, start + 256, 1)).tobytes()

    sprites = list(cars())
    depths = [*range(4, 20), 21, *range(24, 43, 2), 45, 48, 51, 54, 57]
    seen = set()

    def hill(t):
        return round(11 * (math.cos(math.pi * min(t, 96) / 48) - 1))

    def player_x(offset):
        return 108 - 2 * round(54 * offset / 40)

    def overlay(offset, bend, phase, player, t):
        rise = hill(t)
        assert phase // 4 == t % 64
        image = Image.new("L", (256, 64))
        if rise:
            image.paste(3, (0, 64 + rise, 256, 64))
        step = ((phase + 68) & 255) // 4
        z = depths[step % 32]
        z += round(rise * max(0, z - 20) / 37)
        traffic = 3 + sum(z >= threshold for threshold in (10, 24, 40))
        x = (center(z, offset, bend, t, phase) & ~1) + (1 if step >= 32 else -1) * (8 + z + z // 4)
        car = sprites[traffic]
        x = (x + 4 - car.width // 2) & ~7
        ridge = road_depth(0, t, phase)
        y = (2 * (z - ridge) if z < ridge else
             next(i for i in range(64) if road_depth(i, t, phase) >= z))
        visible = max(0, min(car.height, 6 + y))
        if visible:
            image.paste(car.crop((0, 0, car.width, visible)), (x, 6 + y - visible))
        hero = sprites[player - 18 if player >= 25 else player]
        image.paste(hero, (player_x(offset), 36 + rise), hero.point(lambda p: 255 if p else 0))
        seen.update((player, traffic))
        return image

    def verify(previous=None, *, parked=False):
        start = state()[0]
        elapsed = 0
        while not parked and state()[0] == start:
            elapsed += run(0, 400)
            assert elapsed < 300000, state()
        _, _, _, _, offset, bend, phase, _, _ = state()
        t, scroll, limit = struct.unpack("<BbB", memory(0x15a, 3))
        assert scroll == hill(t) and limit == 130, (t, scroll, limit)
        layer = overlay(offset, bend, phase, memory(0x160, 1)[0], t).tobytes()
        vram = memory(0x8000, 32768)
        if previous is not None and AUDIT:
            assert state()[0] == previous[0] + 1
            changed = sum(a != b for base in (0, 24576)
                          for a, b in zip(vram[base:base+8192], previous[1][base:base+8192]))
            stores = int.from_bytes(memory(0x10f, 2), "little")
            assert stores == changed, (state(), stores, changed)
            writes.append(stores)
        for z, row in enumerate(projected(offset, bend, phase, t)):
            for x, expected in enumerate(row):
                addr = (x // 8) * 256 + 129 - z
                mask = 128 >> (x % 8)
                actual = (8 if vram[addr] & mask else 0) | (4 if vram[addr + 24576] & mask else 0)
                assert actual == expected, (state(), x, z, actual, expected)
                car = (2 if vram[addr + 8192] & mask else 0) | (1 if vram[addr + 16384] & mask else 0)
                assert car == layer[z * 256 + x], (state(), x, z, car, layer[z * 256 + x])
        return state()[0], vram

    request(2)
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
            break
    else:
        raise AssertionError(("boot timed out", state()))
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

    verify_banks()
    rows = list(road_rows())
    writes = []
    verify(parked=True)
    assert state()[1] == 0
    run(2)
    initial = screen()
    initial.save(BUILD / "road.png")
    sky = initial.crop((0, 90, 256, 126)).convert("RGB")
    palette = sky.getcolors()
    assert palette and len(palette) == 2, palette
    blue, white = sorted(color for _, color in palette)
    assert blue[2] > blue[1] > blue[0] and white == (224, 224, 192), (blue, white)
    assert sky == Image.composite(Image.new("RGB", sky.size, white),
                                  Image.new("RGB", sky.size, blue), skyline())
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
    previous_frame = verify()
    # Cover a complete 128-step profile including both signs of relief.
    visited = set()
    for _ in range(320):
        previous_frame = verify(previous_frame)
        visited.add(memory(0x15a, 1)[0])
    assert visited == set(range(128)), visited
    # White is shared with the stripes. Red and black identify car-only pixels.
    colors = {0: 3, 32: 2, 224: 1}
    samples = []
    poses = []
    previous = -1
    captures = {}
    capture_steps = (32, 48, 80, 96)
    horizons = set()
    vanishing_points = set()
    car_box = (104, 159, 152, 187)
    turns = {0: initial.crop(car_box)}
    for step in range(330):
        if step % 75 == 0:
            key(LEFT, step % 150 == 0)
            key(RIGHT, step % 150 != 0)
        while True:
            result = request(50, haltExit=True, maxFrames=1, maxCycles=12000)
            assert not result["halted"], result
            current = state()
            if current[0] != previous:
                t = memory(0x15a, 1)[0]
                player = memory(0x160, 1)[0]
                layer = overlay(*current[4:7], player, t)
                displayed = Image.new("L", (256, 74), 3)
                top = 5 - hill(t)
                displayed.paste(sky.crop((0, 36 - top, 256, 36)).getchannel("R").point(
                    lambda r: int(r == white[0])), (0, 0))
                displayed.paste(layer, (0, top))
                poses.append(displayed.tobytes())
                previous = current[0]
            if result["frames"]:
                break
        scan = screen()
        if step in (5, 14, 80, 89):
            side = 1 if step < 75 else 2
            assert player == (side if step % 75 == 5 else 24 + side), (step, player)
            x = min(208, max(0, player_x(current[4]) - 4))
            turns[player] = scan.crop((x, 159, x + 48, 187))
        horizon = next(y for y in range(126, 149) if scan.getpixel((0, y))[:3] not in (blue, white))
        horizons.add(horizon)
        grass = scan.getpixel((0, horizon))
        road = [x for x in range(256) if scan.getpixel((x, horizon)) != grass]
        vanishing_points.add((road[0] + road[-1] + 1) // 2)
        assert scan.crop((0, horizon - 36, 256, horizon)).convert("RGB") == sky
        assert scan.crop((0, 0, 256, horizon - 36)).convert("RGB").getcolors() == [
            (256 * (horizon - 36), blue)]
        assert all(scan.getpixel((x, 189))[:3] != (0, 0, 0) for x in range(256))
        assert not scan.crop((0, 190, 256, 256)).convert("RGB").getbbox()
        image = scan.crop((0, 121, 256, 195))
        if t in capture_steps:
            captures[t] = scan.crop((0, 0, 256, 195))
        samples.append((len(poses) - 1, bytes(colors[g] if r in (0, 224) else 0
                                            for r, g, _, _ in image.get_flattened_data())))
    assert horizons == set(range(126, 149)), horizons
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
        for _ in range(450):
            run(1)
            if state()[4] == limit and memory(0x15a, 1)[0] == 46:
                break
        else:
            raise AssertionError(("edge not reached", state()))
        key(direction, False)
        run(5)
        _, vram = verify()
        assert state()[4] == limit and memory(0x160, 1)[0] == 0
        scan = screen()
        drop = -hill(memory(0x15a, 1)[0])
        on_grass = 0
        for y in range(162, 184):
            for x in range(left, left + 40):
                if sprites[0].getpixel((x - left, y - 162)) != 2:
                    continue
                assert scan.getpixel((x, y))[:2] == (224, 32), (direction, x, y)
                addr = (x // 8) * 256 + 255 - y + drop
                if not (vram[addr] | vram[24576 + addr]) & (128 >> (x % 8)):
                    on_grass += 1
        assert on_grass > 100, (direction, on_grass)
        offroad.paste(scan.crop((0, 0, 256, 195)), (0 if direction == LEFT else 256, 0))
    offroad.resize((1024, 390), Image.Resampling.NEAREST).save(BUILD / "offroad.png")
    for _ in range(300):
        if memory(0x15a, 1)[0] == 41:
            break
        run(1)
    key(UP, False)
    key(DOWN, True)
    run(40)
    assert state()[1] == 0, state()
    assert hill(memory(0x15a, 1)[0]) == -22, "did not stop on the crest"
    parked = verify(parked=True)
    run(10)
    assert parked == (state()[0], memory(0x8000, 32768))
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
