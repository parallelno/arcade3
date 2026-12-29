"""Compile exact road changes into eight banks of executable 8080 code."""
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from race import PAINT, road_rows

OUT = Path("build")
ASM = Path("tools/local/v6asm/target/release/v6asm.exe")


def assemble(name, lines):
    source = OUT / (name + ".asm")
    binary = OUT / (name + ".BIN")
    source.write_text("\n".join(lines) + "\n", encoding="ascii")
    subprocess.run([ASM, source, "-o", binary], check=True)
    return binary.read_bytes()


def transition(planes, pose, delta, old_mark):
    # Relative to the new center byte, including carries across column boundaries.
    shift, old_alignment = divmod(pose // 2 + delta, 4)
    previous = planes[old_alignment * 2 + old_mark]
    changes = []
    for plane, pixels in enumerate(planes[pose]):
        for x, value in enumerate(pixels):
            old = x - shift
            if value != (previous[plane][old] if 0 <= old < 64 else 0):
                column = x + 96 * plane
                if changes and len(changes[-1]) == 2 and changes[-1][0] == column - 1:
                    changes[-1] += (value,)
                else:
                    changes.append((column, value))
    return tuple(changes)


def store_code(piece):
    # D is the center column (10..21). L stays on the same scanline.
    column, *values = piece
    code = ["    mov a, d", f"    adi {96 + column}", "    mov h, a"]
    for i, value in enumerate(values):
        if i:
            code.append("    inr h")
        x = (column + i) % 96
        if x < 22 or x >= 43:
            if i:
                code.append("    mov a, h")
            if column >= 96:
                code.append("    cpi 224")
                outside = "c"
            elif x < 22:
                code.append("    cpi 128")
                outside = "c"
            else:
                code.append("    cpi 160")
                outside = "nc"
            if i + 1 == len(values):
                code.append("    r" + outside)
            else:
                code.append(f"    j{outside} @second")
        code.extend([f"    mvi m, {value}", "    inr c"])
        if not i and len(values) == 2:
            code.append("@second:")
    return code + ["    ret"]


def bank_code(entries, addresses):
    # Reuse common endings by jumping into already emitted call sequences.
    code, tails = [], {}
    for sequence in sorted(set(entries) - {()}, key=lambda seq: (-len(seq), seq)):
        for i, piece in enumerate(sequence):
            tail = sequence[i:]
            if tail in tails:
                if i:
                    code.append("    jmp " + tails[tail])
                break
            label = f"t{len(tails)}"
            tails[tail] = label
            op = "jmp" if len(tail) == 1 else "call"
            code.extend([label + ":", f"    {op} {addresses[piece]}"])
    return [".org 0xa000", *("    .word " + tails.get(seq, "0") for seq in entries), *code]


def bake():
    rows = list(road_rows())
    banks = [[] for _ in range(8)]
    init = ["initial_road:", "    mvi c, 255"]
    pieces = {}
    for z in range(64):
        planes = []
        for pose in range(8):
            row = rows[z * 8 + pose // 2 + (pose & 1) * 4]
            planes.append([bytes(sum(128 >> i for i in range(8) if row.getpixel((x + i, 0)) & bit)
                                 for x in range(0, 512, 8)) for bit in (8, 4)])
        for plane, pixels in enumerate(planes[0]):
            if not plane:
                full = [x for x, v in enumerate(pixels[16:48]) if v == 255]
                init.extend([f"    lxi h, {(128 + full[0]) * 256 + 129 - z}",
                             f"    call fill_{len(full)}"])
            for x, value in enumerate(pixels[16:48]):
                if value and (plane or value != 255):
                    init.extend([f"    lxi h, {(128 + 96 * plane + x) * 256 + 129 - z}",
                                 f"    mvi m, {value}"])
        for pose in range(8):
            # Six pixels either way covers four pixels of steering plus bending.
            for index in range(16):
                seq = transition(planes, pose, index // 2 - 3, index & 1) if index < 14 else ()
                banks[z // 8].append(seq)
                for piece in seq:
                    pieces.setdefault(piece, f"store_{len(pieces)}")
    code = [".org 0x2000"]
    for piece, name in pieces.items():
        code.extend([name + ":", *store_code(piece)])
    # Ask the assembler for the addresses rather than duplicating instruction sizes.
    code.extend(f"    .word {name}" for name in pieces.values())
    raw = assemble("STORES", code)
    end = len(raw) - 2 * len(pieces)
    addresses = dict(zip(pieces, struct.unpack_from(f"<{len(pieces)}H", raw, end)))
    (OUT / "STORES.BIN").write_bytes(raw[:end])
    table = ["paint: .byte " + ", ".join(map(str, PAINT)),
             "beam: .byte " + ", ".join(str(110 - 3 * z // 4) for z in range(64))]
    for bank, entries in enumerate(banks):
        name = f"PATCH{bank}"
        data = assemble(name, bank_code(entries, addresses))
        if len(data) > 16384:
            raise ValueError(f"{name} exceeds executable window: {len(data)}")
        (OUT / (name + ".BIN")).write_bytes(data + bytes(len(data) % 2))
        table.extend([f'file_{bank}: .text "{name}  BIN"',
                      f"load_{bank}: .word file_{bank}, 0xa000, {len(data) + len(data) % 2}",
                      "    .byte 0"])
    init.append("    ret")
    for count in range(32, 0, -1):
        init.extend([f"fill_{count}:", "    mov m, c", "    inr h"])
    table.extend([".align 4096", 'stores: .incbin "build/STORES.BIN"',
                  ".if stores != 0x2000", '    .error "transition target base moved"', ".endif",
                  *init, "    ret"])
    (OUT / "scanlines.asm").write_text("\n".join(table) + "\n", encoding="ascii")


if __name__ == "__main__":
    bake()
