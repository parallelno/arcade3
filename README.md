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
.\make.cmd profile   # benchmark a fixed 1,200-refresh drive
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

The build uses `src\skyline.png`, a 16-color crop of the supplied city
reference, and `ref\Pixel Art Sports Car Turning Sprite Sheet.png`.
The straight and left poses are filtered to sprite size; the right turn
mirrors the left. Traffic uses two recolored versions of the straight pose.
The grass and asphalt are solid colors. The AY loop is generated locally.
This is a single sprint, not a frame-for-frame conversion. The skyline
is static, with one approaching obstacle at a time and simplified impacts.
Keyboard sampling and simulation use the nominal 50 Hz interrupt clock;
the renderer runs independently, averaging 15.61 fps on the v6emul drive below.

Lane dashes and striped curbs advance together using fractional travel,
at four paint steps per distance unit. Each step moves the foreground two
scanlines. At 160 km/h that gives about 125 scanlines per second, or 3.9
dash periods of 32 scanlines each. Each render advances at most seven of the sixteen
steps in a period so the stripes keep moving forward even at turbo speed.
This affects only the paint, not traffic, scoring or the race clock.

`src\game.c` runs the race. `src\main.asm` loads the floppy and integrates
the road centerline when steering position or curvature changes.
Each scanline selects one of four two-pixel offsets
and two paint phases. RAM-disk bank 0 holds distant rows, bank 1 is the
backbuffer, and banks 2 and 3 hold closer rows. Bank 2 also holds music.
The 8080 stack streams pairs of road bytes to VRAM. The renderer caches
all 64 source addresses, invalidates traffic rows and defers the six-byte-wide
player window until it can restore the background and draw the car together.
Only old sprite footprints are cleared in the low planes.

The first controls interrupt starts PIT channel 2 in mode 2, repeating every
29,952 ticks (312 lines). Channels 0 and 1 remain available for effects.
The renderer latches the remaining count in 128-tick units (256 CPU cycles)
before starting the player window or a distant traffic band. When there is
enough time before scanout it draws directly, without waiting. Otherwise it
composites in bank 1 and copies the result. Nearby traffic stays buffered;
when old or new traffic intersects the player band, both use the buffer.

`src\race.py` defines the artwork and `src\assets.py` emits planar graphics,
compiled four-plane sprites and compressed AY streams. Vehicle and dashboard
columns use immediate writes, registers for solid bytes and shared code for
identical column endings. Unchanged dashboard values skip formatting and drawing.
`src\test.py` drives the booted disk with keyboard input, checks projected
centers, framebuffer pixels, parked-car stability, road templates and AY data,
and saves screenshots in `build`.

## Profiling

`profile` counts completed renders against emulated 3 MHz CPU cycles, not
host time. It holds Up for six 200-refresh blocks, adding Space in the
second and Right in the fourth. The cost table estimates CPU shares from
the program counter at randomized cycle intervals. Interrupt time is
counted separately from the interrupted work. Loading is excluded.

| Four-plane renderer | FPS | CPU cycles/render |
| --- | ---: | ---: |
| Original | 7.26 | 413,131 |
| Partial row cache, buffered sprites | 14.23 | 210,806 |
| Full row cache, deferred window, forced buffering | 16.40 | 182,913 |
| Full row cache, deferred window, PIT scheduling, original stripe speed | 17.24 | 174,055 |
| PIT scheduling with faster stripes | 15.48 | 193,760 |
| Same cadence, twice the foreground displacement | 15.525 | 193,239 |
| Updated skyline and sheet-based cars | 15.61 | 192,205 |

Increasing stripe cadence changes more cached rows per render; stretching
the pattern instead has little effect on cost. The default build completed
374 renders in 1,200 refreshes, with 69 direct player draws and 25 direct
traffic draws. These are emulator measurements,
not hardware timing guarantees. The test compares 240 consecutive road
scanouts with both cars stationary and checks that both direct paths ran.
Drawing everything directly without timing caused visible car flicker. Compiled
road fragments also cost more to select during steering than streaming
the templates, so only sprites and dashboard graphics use baked code.

`scripts\runtime.py` prepares build-local v6gel sources without the unused
halt-on-return and synchronous palette entry. The original tools are not
modified. After the external boot firmware hands off, both emulator targets
stop and fail on any executed HLT.