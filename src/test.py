"""Exercise the floppy with keyboard events in v6emul."""
import re
import socket
import struct
import subprocess
import time
from pathlib import Path

import msgpack
from PIL import Image

BUILD = Path("build")
TOOLS = Path("tools/local")
SYMBOLS = {name: int(addr, 16) for addr, name in re.findall(
    r"^\s*([0-9a-f]+)\s+\w+\s+\w+\s+\d+\s+(\w+)\s*$",
    (BUILD / "arcade.map").read_text(), re.M)}
LEFT, UP, RIGHT, DOWN, SPACE, TAB = 0x25, 0x26, 0x27, 0x28, 0x20, 9


def check(sock, stream):
    def request(cmd, **data):
        packet = msgpack.packb(dict(cmd=cmd, data=data))
        sock.sendall(struct.pack("<I", len(packet)) + packet)
        size, = struct.unpack("<I", stream.read(4))
        reply = msgpack.unpackb(stream.read(size), raw=False)
        assert reply["ok"], reply
        return reply.get("data")

    def run(frames):
        request(50, haltExit=False, maxFrames=frames, maxCycles=0)

    def memory(addr, size):
        return bytes(request(93, addr=addr, len=size)["data"])

    def value(name):
        return int.from_bytes(memory(SYMBOLS[name], 2 if name in ("distance", "score") else 1),
                              "little")

    def key(code, down):
        request(47, scancode=code, action=int(down))

    def state():
        return {name: value(name) for name in (
            "ready", "render_id", "distance", "gear", "speed", "seconds", "position",
            "passes", "damage", "turbos", "score", "result", "v6_action_code")}

    def until(name, target, limit=100):
        for _ in range(limit):
            if value(name) == target:
                return
            run(1)
        raise AssertionError((name, target, state()))

    def capture(name):
        raw = request(-3)
        image = Image.frombytes("RGBA", (raw["width"], raw["height"]), raw["pixels"])
        image.resize((256, 256), Image.Resampling.NEAREST).save(BUILD / (name + ".png"))
        print(name, state())
        assert len(image.getcolors(256)) >= 10

    request(2)
    key(0x70, True)
    key(0x71, True)
    request(5)
    run(220)
    rom = (BUILD / "arcade.rom").read_bytes()
    assert memory(0x100, len(rom)) == rom, "firmware boot failed"
    key(0x70, False)
    key(0x71, False)
    request(6)
    until("ready", 1, 1600)
    run(10)
    capture("start")
    for address, name in ((0x58000, "ROAD"), (0x7C000, "MID"), (0x8C000, "NEAR")):
        data = (BUILD / (name + ".BIN")).read_bytes()
        assert memory(address, len(data)) == data, name
    assert value("setting_music")
    start = value("render_id")
    clock = value("game_updates_required")
    key(UP, True)
    run(200)
    capture("launch")
    assert (value("render_id") - start) % 256 >= 26
    assert (value("game_updates_required") - clock) % 256 >= 190
    assert value("damage") == 7 and value("distance") >= 27
    key(SPACE, True)
    run(15)
    key(SPACE, False)
    assert value("gear")
    key(TAB, True)
    run(20)
    key(TAB, False)
    assert value("turbos") == 2
    key(RIGHT, True)
    run(36)
    key(RIGHT, False)
    capture("bend")
    run(48)
    assert value("position") > 128 and value("passes")
    key(UP, False)
    key(DOWN, True)
    run(80)
    key(DOWN, False)
    assert not value("speed")
    run(1300)
    capture("timeout")
    assert value("result") == 1
    key(SPACE, True)
    run(30)
    key(SPACE, False)
    assert not value("result") and value("damage") == 8 and not value("distance")

    # Aim for a gap in each section; send only normal keyboard events.
    targets = (65, 130, 100, 160, 190, 115, 150, 125, 90, 65,
               135, 100, 100, 65, 125, 160, 115, 190, 165, 100)
    key(UP, True)
    for step in range(165):
        if step in (1, 50, 100):
            key(TAB, True)
        if step in (3, 52, 102):
            key(TAB, False)
        if step in (12, 14):
            key(SPACE, step == 12)
        pos = value("position")
        target = targets[value("distance") // 32]
        key(RIGHT, pos < target - 15)
        key(LEFT, pos > target + 15)
        run(10)
        if value("result"):
            break
    run(25)
    capture("finish")
    assert value("result") == 3 and value("distance") == 640, state()
    assert value("score") == 12800 + 500 * value("passes")
    assert value("passes") + 8 - value("damage") == 20
    field = (BUILD / "FIELD.BIN").read_bytes()
    screen = memory(0x8000, 32768)
    assert screen == memory(0x68000, 32768), "incomplete backbuffer copy"
    for col in range(0, 32768, 256):
        skyline = slice(col + 130, col + 256)
        assert screen[skyline] == field[skyline], ("skyline overwritten", col)
    until("v6_gc_buffer_idx", 48, 550)
    source = (BUILD / "MUSIC.raw").read_bytes()
    for reg in range(14):
        recent = memory(0x78000 + reg * 256 + 16, 32)
        start = reg * 512 + 16
        assert recent == source[start:start + 32], f"AY register {reg}"


with socket.socket() as reservation:
    reservation.bind(("127.0.0.1", 0))
    port = reservation.getsockname()[1]
with subprocess.Popen([
    TOOLS / "v6emul/v6emul.exe", "--serve", "--tcp-port", str(port),
    "--boot-rom", TOOLS / "devector/boot/boots.bin",
    "--fdd", BUILD / "arcade.fdd", "--frame-mode", "borderless"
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
print("Boot, controls, collision, timeout, replay, finish, screen integrity and AY passed.")
