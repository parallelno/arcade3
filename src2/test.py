"""Drive the banked road and two-plane cars, checking VRAM and scanout."""
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack
from PIL import Image
from bake import cars

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from race import PAINT, road_rows

AUDIT = "--audit" in sys.argv
BUILD = Path("build/audit" if AUDIT else "build")
TOOLS = Path("tools/local")
LEFT, UP, RIGHT, DOWN = range(0x25, 0x29)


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

    def center(z, offset, bend):
        return 128 + (offset * 4 * z + bend * z * (65 - z) // 2) // 256

    def projected(offset, bend, phase):
        for z in range(64):
            mid = center(z, offset, bend)
            row = rows[z * 8 + (((PAINT[z] - phase) & 8) >> 1) + ((mid & 6) >> 1)]
            start = 256 - (mid & ~7)
            yield row.crop((start, 0, start + 256, 1)).tobytes()

    sprites = list(cars())
    depths = [*range(4, 20), 21, *range(24, 43, 2), 45, 48, 51, 54, 57]
    seen = set()

    def overlay(offset, bend, phase, player):
        image = Image.new("L", (256, 64))
        step = ((phase + 68) & 255) // 4
        z = depths[step % 32]
        traffic = 3 + sum(z >= threshold for threshold in (10, 24, 40))
        x = (center(z, offset, bend) & ~1) + (1 if step >= 32 else -1) * (8 + z + z // 4)
        car = sprites[traffic]
        x = (x + 4 - car.width // 2) & ~7
        image.paste(car, (x, 6 + z - car.height))
        hero = sprites[player]
        image.paste(hero, (112, 36), hero.point(lambda p: 255 if p else 0))
        seen.update((player, traffic))
        return image.tobytes()

    def verify(previous=None, *, parked=False):
        start = state()[0]
        elapsed = 0
        while not parked and state()[0] == start:
            elapsed += run(0, 400)
            assert elapsed < 300000, state()
        _, _, _, _, offset, bend, phase, _, _ = state()
        layer = overlay(offset, bend, phase, memory(0x155, 1)[0])
        vram = memory(0x8000, 32768)
        if previous is not None and AUDIT:
            assert state()[0] == previous[0] + 1
            changed = sum(a != b for base in (0, 24576)
                          for a, b in zip(vram[base:base+8192], previous[1][base:base+8192]))
            stores = int.from_bytes(memory(0x10f, 2), "little")
            assert stores == changed, (state(), stores, changed)
            writes.append(stores)
        for z, row in enumerate(projected(offset, bend, phase)):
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
        assert memory(0x18000, len(drivers)) == drivers
        for bank in range(8):
            code = (BUILD / f"PATCH{bank}.BIN").read_bytes()
            assert memory(0x1a000 + bank * 65536, len(code)) == code, bank

    verify_banks()
    rows = list(road_rows())
    writes = []
    verify(parked=True)
    assert state()[1] == 0
    run(2)
    screen().save(BUILD / "road.png")
    key(UP, True)
    run(150)
    assert state()[1] == 112, state()
    run(1)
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
    if not AUDIT:
        print(f"{count} renders / {cycles} cycles = {count * 3_000_000 / cycles:.3f} fps, "
              f"{cycles / count:.0f} cycles/render; steering {steering * 3_000_000 / (440 * 59904):.3f} fps")
    assert state()[7], "beam guard never fired"
    previous_frame = verify()
    for _ in range(16):
        previous_frame = verify(previous_frame)
    key(LEFT, True)
    # White is shared with the stripes. Red and black identify car-only pixels.
    colors = {0: 3, 32: 2, 224: 1}
    samples = []
    poses = []
    previous = -1
    for _ in range(244):
        run(1)
        current = state()
        if current[0] != previous:
            poses.append(overlay(*current[4:7], memory(0x155, 1)[0]))
            previous = current[0]
        image = screen().crop((0, 126, 256, 190))
        samples.append((len(poses) - 1, bytes(colors[g] if r in (0, 224) else 0
                                            for r, g, _, _ in image.get_flattened_data())))
    for i, (index, pixels) in enumerate(samples[4:-4], 4):
        assert any(all(a == b or (a == 1 and not b) for a, b in zip(pixels, pose))
                   for pose in poses[max(0, index - 1):index + 2]), ("mixed car scanout", i)
    key(LEFT, False)
    key(RIGHT, True)
    previous_frame = verify()
    for _ in range(48):
        previous_frame = verify(previous_frame)
    if AUDIT:
        print(f"{len(writes)} frames: {sum(writes) / len(writes):.1f} road stores/frame, "
              f"range {min(writes)}..{max(writes)}, no redundant writes")
    key(RIGHT, False)
    key(UP, False)
    key(DOWN, True)
    run(40)
    assert state()[1] == 0, state()
    parked = verify(parked=True)
    run(10)
    assert parked == (state()[0], memory(0x8000, 32768))
    verify_banks()
    assert seen == set(range(7)), seen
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
