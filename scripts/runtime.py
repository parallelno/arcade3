"""Prepare the pinned v6gel startup and interrupt-only palette entry."""
import re
from pathlib import Path

engine = Path("tools/local/v6gel/engine")
out = Path("build")

# main never returns. Tail-enter it instead of linking the CRT halt-on-return.
startup = (engine / "v6.asm").read_text(encoding="utf-8")
startup, count = re.subn(r"(?m)^ +CALL __entry\b.*\n\s*DI\b.*\n\s*HLT\b.*\s*\Z",
                         "    JMP __entry\n", startup)
if count != 1:
    raise ValueError("Unexpected v6gel entry sequence")

# set_palette and set_palette_int share a section. Only the IRQ entry is used.
utils = (engine / "misc/v6_utils.asm").read_text(encoding="utf-8")
before, entry, after = utils.partition("set_palette:\n")
wait, irq, body = after.partition("set_palette_int:")
if not entry or not irq or wait.strip() != "hlt":
    raise ValueError("Unexpected v6gel palette entry sequence")
(out / "misc").mkdir(exist_ok=True)
(out / "misc/v6_utils.asm").write_text(before + irq + body, encoding="utf-8")
(out / "v6.asm").write_text(startup, encoding="utf-8")
