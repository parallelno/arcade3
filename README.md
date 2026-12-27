# Skyline Sprint for Vector 06C

A one-stage 8080 highway racer. Beat the 31-second clock, pass traffic and
avoid the shoulder barrels. The bootable floppy uses one 256 KiB RAM disk
on port `$11` and AY music. Boot the **FDD** in drive A, not the ROM alone.

## Windows x64

From the repository root:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-dev.ps1
.\make.cmd           # build\arcade.fdd, arcade.rom and arcade.map
.\make.cmd run       # build and launch Devector
.\make.cmd test      # boot and drive two races in v6emul
```

Setup uses PowerShell, curl.exe, tar.exe and internet access on a fresh
machine. It installs the pinned Arcade1/Arcade2 toolchain under `tools\local`
and `.venv`: GNU Make, v6clang, v6asm/v6fdd, v6gel, Salvador, the emulators
and managed Python. No sibling checkout or video is needed to build.

## Drive

- **Up** starts the clock and accelerates. **Down** brakes.
- **Left / Right** steer. Counter the outward drift on bends. Grass slows you.
- **Space** toggles low/high gear. Launch in low, steer left around the first
  car, then shift near 150 km/h. High gear tops out at 282 km/h.
- **Tab** uses one of three two-second turbos, up to 340 km/h.
- Each impact halves speed, cancels boost and costs one damage segment.
  Passes earn 500 points in addition to the distance score. Empty the
  distance gauge before time or damage runs out. **Space** restarts.

## Reference and implementation

The local `ref\gameplay01.mp4` runs 66.3 seconds at 30 fps. The opening
shows steering at rest, then acceleration, a low/high shifter, striped
curbs, moving lane dashes, trees, barrels and traffic. At 46 seconds the
speed reads 282 km/h. The horizon and dashboard begin at approximately
49% and 74% of the image; the demo places them at rows 126 and 190 of 256.
The car stays near the bottom center while the road moves beneath it.

The pixel art, route and three-channel AY loop are generated locally.
This is a single sprint, not a frame-for-frame conversion. The skyline
is static, with one approaching obstacle at a time and simplified impacts.
Keyboard sampling and simulation use the nominal 50 Hz interrupt clock;
the renderer draws about seven frames per second in v6emul.

`src\game.c` runs the race. `src\main.asm` loads the floppy and integrates
the road centerline. Each scanline selects one of four two-pixel offsets
and two paint phases. RAM-disk bank 0 holds distant rows, bank 1 is the
backbuffer, and banks 2 and 3 pair closer rows with music and sprites.
`src\race.py` defines the artwork and `src\assets.py` emits planar graphics,
masked sprite routines and compressed AY streams. `src\test.py` drives
the booted disk with keyboard input, checks the framebuffer and AY data,
and saves screenshots in `build`.