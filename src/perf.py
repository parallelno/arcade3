"""Sample instruction addresses at jittered cycle intervals during a fixed drive."""
from collections import Counter
from random import Random


def profile(symbols, run, key, value):
    s = symbols

    def region(pc):
        if s["clear_player"] <= pc < s["project_road"]:
            return "Clear sprite footprints"
        if s["prepare_player"] <= pc < s["blit_pair"]:
            return "Player window restore"
        if s["project_road"] <= pc < s["prepare_player"]:
            if (s["road_pixels"] <= pc < s["first_done"] or
                    s["second_pixels"] <= pc < s["row_done"]):
                return "Road pixel writes"
            return "Road geometry and setup"
        if s["draw_gate"] <= pc < s["cache_player"]:
            return "Race signals"
        if s["blit_pair"] <= pc < s["draw_gate"]:
            width = value("columns")
            if width in (6, 32):
                return "Buffered road to VRAM"
            if width in (4, 5):
                return "Sprite regions to VRAM"
            return "Dashboard"
        if s["cache_player"] <= pc < s["draw_traffic"]:
            return "Actor cache fills"
        if (s["draw_traffic"] <= pc < s["draw_player"] or
                s["prop_cache"] <= pc < s["prop_cache"] + 2048 or
                s["traffic_cache"] <= pc < s["traffic_cache"] + 2048):
            return "Traffic sprites"
        if (s["draw_player"] <= pc < s["draw_screen"] or
                s["player_cache"] <= pc < s["player_cache"] + 2048 or
                s["flame_cache"] <= pc < s["flame_cache"] + 2048 or
                s["dust_cache"] <= pc < s["dust_cache"] + 768):
            return "Player and dust"
        if s["draw_screen"] <= pc < s["finish_blit"]:
            return "Dashboard"
        if s["hud"] <= pc < s["view"]:
            return "Dashboard"
        if s["v6_gc_update"] <= pc < s["v6_gc_pause"]:
            return "AY playback"
        if pc >= s["setting_sfx"] or pc < s["bump_sound"]:
            return "Other IRQ and sound"
        if s["move"] <= pc < s["setting_sfx"]:
            return "Simulation and main loop"
        return "Scene setup and helpers"

    rng = Random(8080)
    hits = Counter()
    elapsed = renders = players = traffic = 0
    # Same six 200-refresh input blocks for every build. Read the byte counter
    # per block to tolerate wraparound. RUN_HEADLESS stops on instruction edges.
    for code, down in [(0x26, True), (0x20, True), (0x20, False),
                       (0x27, True), (0x27, False), (0x26, True)]:
        key(code, down)
        start = value("render_id")
        player_start = value("direct_count")
        traffic_start = value("traffic_count")
        remaining = 200
        while remaining:
            sample = run(remaining, rng.randrange(800, 4001))
            elapsed += sample["cc"]
            remaining -= sample["frames"]
            hits[region(sample["pc"])] += 1
        renders += (value("render_id") - start) % 256
        players += (value("direct_count") - player_start) % 256
        traffic += (value("traffic_count") - traffic_start) % 256
    assert not value("result") and value("distance") > 0
    print(f"{renders} renders / {elapsed} cycles = {renders * 3_000_000 / elapsed:.3f} fps")
    print(f"Direct draws: {players} player, {traffic} traffic")
    print(f"Estimated cost ({hits.total()} PC samples, {elapsed / renders:.0f} cycles/render)")
    for name, count in hits.most_common():
        share = count / hits.total()
        print(f"{name:26} {share:6.1%} {share * elapsed / renders:8.0f}")
