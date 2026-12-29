"""Boot the road-only floppy, verify VRAM and measure completed redraws."""
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from race import PAINT, road_rows

BUILD = Path("build")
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

    def projected(offset, bend, phase):
        for z in range(64):
            mid = 128 + (offset * 4 * z + bend * z * (65 - z) // 2) // 256
            row = rows[z * 8 + (((PAINT[z] - phase) & 8) >> 1) + ((mid & 6) >> 1)]
            start = 256 - (mid & ~7)
            yield row.crop((start, 0, start + 256, 1)).tobytes()

    def verify(previous=None, *, parked=False):
        start = state()[0]
        elapsed = 0
        while not parked and state()[0] == start:
            elapsed += run(0, 400)
            assert elapsed < 300000, state()
        _, _, _, _, offset, bend, phase, _, _ = state()
        vram = memory(0x8000, 32768)
        if previous is not None:
            assert state()[0] == previous[0] + 1
            changed = sum(a != b for a, b in zip(vram, previous[1]))
            stores = int.from_bytes(memory(0x10f, 2), "little")
            assert stores == changed, (state(), stores, changed)
            writes.append(stores)
        for z, row in enumerate(projected(offset, bend, phase)):
            for x, expected in enumerate(row):
                addr = (x // 8) * 256 + 129 - z
                mask = 128 >> (x % 8)
                actual = (8 if vram[addr] & mask else 0) | (4 if vram[addr + 24576] & mask else 0)
                assert actual == expected and not (vram[addr + 16384] & mask), (
                    state(), x, z, actual, expected)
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
        for bank in range(8):
            code = (BUILD / f"PATCH{bank}.BIN").read_bytes()
            assert memory(0x1a000 + bank * 65536, len(code)) == code, bank

    verify_banks()
    rows = list(road_rows())
    writes = []
    verify(parked=True)
    assert state()[1] == 0
    key(UP, True)
    run(150)
    assert state()[1] == 112, state()
    run(1)
    start = state()[0]
    cycles = 0
    for direction in (LEFT, RIGHT, LEFT, RIGHT, LEFT, RIGHT):
        key(direction, True)
        cycles += run(200)
        key(direction, False)
        assert state()[2] == (40 if direction == LEFT else -40), state()
    count = state()[0] - start
    print(f"{count} renders / {cycles} cycles = {count * 3_000_000 / cycles:.3f} fps, "
          f"{cycles / count:.0f} cycles/render")
    assert state()[7], "beam guard never fired"
    previous_frame = verify()
    for _ in range(16):
        previous_frame = verify(previous_frame)
    key(LEFT, True)
    # A refresh can straddle renders, but no scanline should mix two poses.
    colors = {64: 0, 192: 4, 96: 8, 224: 12}
    samples = []
    poses = []
    previous = -1
    for _ in range(124):
        run(1)
        current = state()
        if current[0] != previous:
            poses.append(list(projected(*current[4:7])))
            previous = current[0]
        red = screen().crop((0, 126, 256, 190)).getchannel("R").tobytes()
        samples.append((len(poses) - 1, bytes(colors[v] for v in red)))
    for i, (index, pixels) in enumerate(samples[4:-4], 4):
        for z in range(64):
            line = pixels[z * 256:(z + 1) * 256]
            assert any(line == p[z] for p in poses[index - 1:index + 2]), ("mixed scanline", i, z)
    key(LEFT, False)
    key(RIGHT, True)
    previous_frame = verify()
    for _ in range(48):
        previous_frame = verify(previous_frame)
    print(f"{len(writes)} frames: {sum(writes) / len(writes):.1f} VRAM stores/frame, "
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
    screen().save(BUILD / "road.png")
    print("Road pixels, PIT guard and arrow controls passed.", state())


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
