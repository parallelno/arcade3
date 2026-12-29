"""Bake sparse 8080 updates for the two visible road planes."""
import sys
from itertools import groupby
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from race import PAINT, road_rows


def candidates(variants, shift, pixels):
    # Four pixels of steering plus one bend step can cross three 2px bins.
    changed = set()
    for delta in range(-3, 4):
        whole, prior = divmod(shift + delta, 4)
        for phase in (0, 4):
            old = variants[phase + prior]
            changed.update(i for i in range(1, len(pixels) - 1) if old[i - whole] != pixels[i])
    for _, group in groupby(enumerate(sorted(changed)), lambda pair: pair[1] - pair[0]):
        cols = [col for _, col in group]
        yield cols[0], pixels[cols[0]:cols[-1] + 1]


def bake():
    rows = list(road_rows())
    table = ["paint: .byte " + ", ".join(map(str, PAINT)),
             "beam: .byte " + ", ".join(str(110 - 3 * z // 4) for z in range(64)),
             ".align 16", "directory:"]
    init = ["initial_road:", "    mvi c, 255"]
    code, pieces = [], {}
    for z in range(64):
        planes = [[bytes(sum(128 >> i for i in range(8) if row.getpixel((x + i, 0)) & bit)
                         for x in range(0, 512, 8)) for row in rows[z * 8:z * 8 + 8]]
                  for bit in (8, 4)]
        # Only the solid asphalt interior needs seeding before the first update.
        inside = [i for i in range(16, 48) if planes[0][0][i] == 255]
        init.extend([f"    lxi h, {(112 + inside[0]) * 256 + 129 - z}",
                     f"    call fill_{len(inside)}"])
        for pose in range(8):
            name = f"row_{z}_{pose}"
            table.append(f"    .word {name}")
            code.append(name + ":")
            calls = []
            for plane, variants in enumerate(planes):
                for first, data in candidates(variants, pose % 4, variants[pose]):
                    # Center column is 10..21. Only outer pieces need clipping.
                    clip = first < 22 or first + len(data) > 43
                    label = pieces.setdefault((data, clip), f"piece_{len(pieces)}")
                    calls.append((96 + first + 64 * plane, label))
            for index, (column, label) in enumerate(calls):
                op = "jmp" if index == len(calls) - 1 else "call"
                code.extend([f"    mvi a, {column}", f"    {op} {label}"])
    init.append("    ret")
    for count in range(32, 0, -1):
        init.extend([f"fill_{count}:", "    mov m, c", "    inr h"])
    init.append("    ret")
    for (data, clip), name in pieces.items():
        code.extend([name + ":", "    add d", "    mov h, a"])
        for i, value in enumerate(data):
            if i:
                code.append("    inr h")
            code.extend([f"    mvi a, {value}", "    cmp m"])
            if clip:
                code.append("    cnz clipped_store")
            else:
                code.extend([f"    jz {name}_skip_{i}", "    mov m, a", "    inx b",
                             f"{name}_skip_{i}:"])
        code.append("    ret")
    Path("build/scanlines.asm").write_text("\n".join(table + init + code) + "\n", encoding="ascii")


if __name__ == "__main__":
    bake()
