"""Exercise the floppy with keyboard events in v6emul."""
import re
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import msgpack
from PIL import Image
from assets import planes
from race import artwork, gates, road_rows, text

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

    def run(frames, cycles=0):
        result = request(50, haltExit=True, maxFrames=frames, maxCycles=cycles)
        assert not result["halted"], f"HLT at PC={result['pc']:04x}"
        return result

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

    def screen_image():
        raw = request(-3)
        image = Image.frombytes("RGBA", (raw["width"], raw["height"]), raw["pixels"])
        return image.resize((256, 256), Image.Resampling.NEAREST)

    def capture(name):
        image = screen_image()
        image.save(BUILD / (name + ".png"))
        print(name, state())
        assert len(image.getcolors(256)) >= 10

    def verify_screen(message=False):
        # The unbuffered road intentionally differs from bank 1. Reconstruct
        # the displayed frame from the source artwork, not the blit rectangles.
        image = field.copy()
        distance = value("distance")
        section, depth = divmod(distance, 32)
        index = min(section, 19)
        bend = turns[index] + turns[min(index + (depth >= 16), 19)]
        bend = max(-3, min(3, bend))
        offset = 128 - value("position")
        offset += offset - max(-80, min(80, offset))
        centers = bytes(max(0, min(255, 128 + (offset + bend * (64 - z)) * z // 64))
                        for z in range(64))
        assert centers == memory(SYMBOLS["centers"], 64), state()
        phase = value("phase")
        for z, mid in enumerate(centers):
            mark = (paint[z] - phase) & 8
            row = templates[z * 8 + (mark >> 1) + ((mid & 6) >> 1)]
            image.paste(row, ((mid & 248) - 256, 126 + z))

        def place(sprite, x, bottom):
            image.paste(sprite, (x, 256 - bottom - sprite.height),
                        sprite.point(lambda p: 0 if p == 16 else 255))

        spin = value("spin")
        if spin:
            place(groups["BURST"][(24 - spin) // 6], (value("impact_col") - 192) * 8, 90)
        elif not value("hit") and 0 < depth < 30:
            lane = lanes[section]
            z = depth if depth < 16 else 3 * depth - 32
            side = 17 + 2 * z if abs(lane) == 2 else 8 + z + z // 4
            x = centers[z] + (side if lane > 0 else -side if lane < 0 else 0)
            if 16 <= x < 232:
                size = sum(z >= limit for limit in (10, 24, 40))
                kind = 8 if abs(lane) == 2 else 4 * (section % 2)
                assert value("traffic_pose") == len(groups["CAR"]) + kind + size, state()
                place(groups["TRAFFIC"][kind + size], (x - 4 * size) & ~7, 124 - z)
                if section % 2 and 6 <= depth <= 23:
                    offset = 22 + 2 * z + 4 * size + z // 4
                    shoulder = centers[z] + (-offset if section & 4 or section == 11 else offset)
                    if 16 <= shoulder < 232:
                        obj = groups["STREET" if section & 2 else "SCENERY"][(section & 12) + size]
                        place(obj, (shoulder - 4 * size) & ~7, 124 - z)
                        scenery_seen.add(section % 16)
        if value("starting"):
            wave = (1, 2, 3, 4, 4, 3, 5, 6, 7, 7, 6, 5, 3, 4, 3, 2)
            flag = wave[((value("render_id") - 1) // 4) % len(wave)]
            image.paste(panels[9], (72, 62))
            image.paste(panels[flag], (72, 96))
        elif value("launch_ticks"):
            image.paste(panels[10], (72, 62))
        elif distance >= 608:
            image.paste(panels[12 if distance == 640 else 11], (72, 62))
        pose = value("steering") + (2 if value("turn_ticks") >= 9 else 0)
        if spin:
            pose = (1, 2, 4, 2, 1, 3)[(spin - 1) // 4]
        elif value("boost"):
            pose += 10 if value("render_id") & 1 else 5
        assert value("pose") == pose, (state(), pose, value("pose"), spin,
                                        value("steering"), value("turn_ticks"))
        place(groups["CAR"][pose], 112, 72)
        if value("dust_ticks"):
            place(groups["DUST"][(24 - value("dust_ticks")) // 6], 112, 72)
        if message:
            if value("result") != 3:
                title = ("TIME OUT", "WRECKED")[value("result") - 1]
                image.paste(1, (56, 130, 200, 144))
                text(image, 129 - 4 * len(title), 132, title)
            image.paste(1, (56, 144, 200, 158))
            text(image, 65, 146, "SPACE TO RESTART")
        for col, y, digits in [(14, 40, f"{2 * value('speed'):03}"),
                               (14, 8, f"{value('seconds'):02}"), (2, 8, f"{value('score'):05}"),
                               (5, 40, str(value("turbos")))]:
            for i, digit in enumerate(digits):
                place(groups["DIGIT"][int(digit)], (col + i) * 8, y)
        place(groups["GEAR"][value("gear")], 80, 18)
        damage = value("damage")
        for i in range(8):
            place(groups["BAR"][int(distance < 80 * (i + 1))], 176 + i * 8, 40)
            place(groups["BAR"][2 if i < damage else 0], 184 + i * 8, 9)
        expected = bytes(planes(image))
        actual = memory(0x8000, 32768)
        if actual != expected:
            addr = next(i for i in range(len(actual)) if actual[i] != expected[i])
            raise AssertionError((state(), hex(0x8000 + addr), actual[addr], expected[addr],
                                  pose, spin, value("dust_ticks"), value("buffered")))

    def check_render():
        start = value("render_id")
        elapsed = 0
        while value("render_id") == start:
            elapsed += run(0, 400)["frames"]
            assert elapsed < 10, state()
        verify_screen()
        run(10 - elapsed)

    def track_stripes(refreshes):
        phase = value("phase")
        advance = 0
        for _ in range(refreshes):
            run(1)
            if value("dust_ticks") and value("damage") == 8:
                events.add("dust")
            if value("spin"):
                impacts.add((value("traffic_pose"), value("pose")))
            current = value("phase")
            step = (current - phase) % 256
            assert step < 8, ("ambiguous or reversed stripe motion", step, state())
            advance += step
            phase = current
        return advance

    request(2)
    key(0x70, True)
    key(0x71, True)
    request(5)
    # The machine's external boot firmware can halt while waiting for reset.
    request(50, haltExit=False, maxFrames=220, maxCycles=0)
    rom = (BUILD / "arcade.rom").read_bytes()
    assert memory(0x100, len(rom)) == rom, "firmware boot failed"
    assert "set_palette" not in SYMBOLS and "set_palette_int" in SYMBOLS
    key(0x70, False)
    key(0x71, False)
    request(6)
    until("ready", 1, 1600)
    run(10)
    capture("start")
    def verify_templates():
        for address, name in ((0x18000, "CARS"), (0x28000, "SCENE"), (0x38000, "STREET"),
                              (0x48000, "GATES"), (0x58000, "ROAD"),
                              (0x7C000, "MID"), (0x8C000, "NEAR")):
            data = (BUILD / (name + ".BIN")).read_bytes()
            assert memory(address, len(data)) == data, name

    verify_templates()
    assert value("setting_music")
    if sys.argv[1:] == ["--profile"]:
        from perf import profile
        profile(SYMBOLS, run, key, value)
        return
    field, groups = artwork()
    panels = gates(field)
    templates = list(road_rows())
    paint = memory(SYMBOLS["paint"], 64)
    lanes = struct.unpack("20b", memory(SYMBOLS["lanes"], 20))
    turns = struct.unpack("20b", memory(SYMBOLS["turns"], 20))
    parked = screen_image().crop((112, 160, 152, 184)).tobytes()
    for _ in range(120):
        run(1)
        assert screen_image().crop((112, 160, 152, 184)).tobytes() == parked, "car flicker"
    for _ in range(6):
        check_render()
    key(LEFT, True)
    check_render()
    check_render()
    assert value("position") == 128 and value("pose") == 0, state()
    key(LEFT, False)
    key(RIGHT, True)
    run(20)
    key(RIGHT, False)
    check_render()
    assert value("seconds") == 45 and value("position") == 128
    start = value("render_id")
    clock = value("game_updates_required")
    events, impacts, scenery_seen = set(), set(), set()
    key(UP, True)
    advance = track_stripes(200)
    capture("launch")
    assert (value("render_id") - start) % 256 >= 40
    interrupts = (value("game_updates_required") - clock) % 256
    assert interrupts >= 190, interrupts
    assert value("damage") == 7 and value("distance") >= 27
    assert "dust" in events
    burst = len(groups["CAR"]) + len(groups["TRAFFIC"]) + len(groups["SCENERY"])
    assert len({frame for frame, _ in impacts if burst <= frame < burst + 4}) >= 3, impacts
    assert {3, 4} <= {pose for _, pose in impacts}, impacts
    assert abs(advance - 4 * value("distance")) <= 8, (advance, state())
    key(SPACE, True)
    run(15)
    key(SPACE, False)
    assert value("gear")
    key(TAB, True)
    run(20)
    key(TAB, False)
    assert value("turbos") == 2
    assert value("boost") and value("dust_ticks")
    key(RIGHT, True)
    run(36)
    key(RIGHT, False)
    capture("bend")
    start = value("render_id")
    advance = track_stripes(48)
    renders = (value("render_id") - start) % 256
    assert renders and advance >= 6 * renders, (advance, renders, state())
    assert value("position") > 128 and value("passes")
    key(UP, False)
    key(DOWN, True)
    run(80)
    key(DOWN, False)
    assert not value("speed")
    run(1300)
    assert not value("result") and value("seconds") > 0, state()
    run(800)
    capture("timeout")
    assert value("result") == 1
    verify_screen(message=True)
    key(SPACE, True)
    run(30)
    key(SPACE, False)
    assert not value("result") and value("damage") == 8 and not value("distance")
    check_render()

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
        distance = value("distance")
        if (step < 3 or step % 5 == 2 or distance // 32 % 2) and distance < 630:
            check_render()
        else:
            run(10)
        if value("result"):
            break
    run(25)
    capture("finish")
    assert scenery_seen == set(range(1, 16, 2)), scenery_seen
    assert value("result") == 3 and value("distance") == 640, state()
    assert value("score") == 12800 + 500 * value("passes")
    assert value("passes") + 8 - value("damage") == 20
    verify_screen(message=True)
    verify_templates()
    until("v6_gc_buffer_idx", 48, 550)
    source = (BUILD / "MUSIC.raw").read_bytes()
    for reg in range(14):
        recent = memory(0x78000 + reg * 256 + 16, 32)
        start = reg * 512 + 16
        assert recent == source[start:start + 32], f"AY register {reg}"

    # Stop with a distant car in view. Inspect actual scanout, not just
    # completed VRAM, across both direct and buffered presentations.
    for code in (UP, LEFT, RIGHT):
        key(code, False)
    key(SPACE, True)
    run(30)
    key(SPACE, False)
    key(UP, True)
    run(80)
    key(UP, False)
    key(DOWN, True)
    run(80)
    key(DOWN, False)
    assert not value("speed") and value("traffic_first") >= 114, state()
    check_render()
    road_box = (0, 126, 256, 190)
    stationary = screen_image().crop(road_box).tobytes()
    player_start = value("direct_count")
    traffic_start = value("traffic_count")
    phases = set()
    for _ in range(240):
        run(1)
        phases.add(value("beam_time"))
        assert screen_image().crop(road_box).tobytes() == stationary, "beam crossed a sprite"
    assert max(phases) <= 234 and any(60 <= t < 232 for t in phases), phases
    assert value("direct_count") != player_start, "player never drawn directly"
    assert value("traffic_count") != traffic_start, "traffic never drawn directly"

    stopped = value("position")
    for direction in (LEFT, RIGHT):
        key(direction, True)
        run(14)
        check_render()
        assert value("position") == stopped and value("pose") == 0, state()
        key(direction, False)
    key(UP, True)
    run(20)
    for direction, sharp in ((LEFT, 3), (RIGHT, 4)):
        key(direction, True)
        run(14)
        check_render()
        assert value("pose") == sharp, state()
        key(direction, False)
    key(UP, False)
    key(TAB, True)
    until("v6_action_code", 16, 5)
    key(TAB, False)
    flame_poses = set()
    for _ in range(45):
        run(1)
        flame_poses.add(value("pose"))
    assert {5, 10} <= flame_poses, flame_poses
    verify_templates()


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
if not sys.argv[1:]:
    print("Boot, controls, collision, timeout, replay, finish, screen integrity and AY passed.")
