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

# Leave disk 0 mapped until the IRQ repairs the interrupted POP. Then
# unmap it while the music player uses disk 1, restoring it before return.
irq_source = (engine / "misc/v6_interruption.asm").read_text(encoding="utf-8")
for marker, replacement in [
    ("RAM_DISK_OFF_NO_RESTORE()", "RAM_DISK_OFF_NO_RESTORE()\n            out RAM_DISK0_PORT"),
    ("RAM_DISK_RESTORE()", "lda sprite_bank\n            out RAM_DISK0_PORT\n            RAM_DISK_RESTORE()"),
]:
    if irq_source.count(marker) != 1:
        raise ValueError(f"Unexpected IRQ mapping: {marker}")
    irq_source = irq_source.replace(marker, replacement)
(out / "misc/v6_interruption.asm").write_text(irq_source, encoding="utf-8")
(out / "v6.asm").write_text(startup, encoding="utf-8")
