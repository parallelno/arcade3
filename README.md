# Skyline Sprint for Vector 06C

A one-stage 8080 highway racer. Beat the 45-second clock, pass traffic and
avoid the shoulder barrels. The bootable floppy uses two 256 KiB RAM disks
on ports `$11` and `$10` and AY music. Boot the **FDD** in drive A, not the ROM alone.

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

## Expanded three-lap race (`src2`, eight RAM disks)

```powershell
.\make.cmd road       # build\road.fdd, road.rom and road.lst
.\make.cmd road-run   # launch the separate floppy in Devector
.\make.cmd road-test  # drive a race and audit VRAM writes in v6emul
.\make.cmd road-profile  # sample CPU usage and frame pacing in v6emul
```

Boot `build\road.fdd` in drive A with eight 256 KiB RAM disks enabled.
The loader sets all colors to black, reads `ref\Loading Screen 256_16_2.png`
in compiled form and fades it in before loading and starting the menu
track. The green 55-pixel meter tracks the 66 file reads after the first
music page. Palette writes during fades run in the upper border. On
restart, the screen fades to black before the redraw and fades back in
after the first complete grid frame. The AY channels mute during the
transition, then resume the menu track at its saved playback position.
Press **Up** to start the three-second countdown. An eight-frame flag
marshal on the left grass waves the field away. Beat both numbered rivals over three laps.
Hold **Up** to accelerate, release to coast, **Down** to brake, and
**Left / Right** to steer the red car while moving. Hold a direction for
nine ticks to enter the sharper pose. The 40-pixel car moves in 2- or
4-pixel steps from x=0 to x=216, reaching the grass on either side.
Steering builds and sheds lateral velocity over eight ticks. Low speed
and bends reduce the lateral response. At 128 km/h or more, bends push
the car outward, with twice the force from 176 km/h. Releasing steering straightens
the car without recentering it. A rear tire beyond the asphalt slows
the car toward a 96 km/h limit (224 km/h on asphalt). Tire dust appears
at launch, on grass and during a spin.

The route opens from three lanes to
four on the highway, merges through three to two in town, then widens
again. Each change starts at the horizon and works toward the player,
moving only the outside edge. The two through lanes keep their width and
center divider. The third lane opens on the right, the fourth on the
left, and narrowing reverses that order. The merge front follows a
divider edge using the same `PAINT` distance at each projected depth.
From row 16 of the projection, three intermediate widths taper the curb
at the moving front rather than ending the lane with a square step.

The rivals drive at 168 and 192 km/h. Two streams of ordinary traffic
drive at 88 and 124 km/h even when the player is parked. Each vehicle
slot prioritizes its rival when visible, otherwise showing a coupe,
pickup, sedan or motorcycle with rider. The faster stream can signal
and move left to pass. A separate roadwork slot allows two vehicles
and a cone or oil barrel to appear together. All use the inverse of the
paint projection for depth and the actual lane pitch at the tire-contact
row for lateral position. Traffic uses `ref\Retro Vehicle Sprite Sheet.png`
and `ref\Retro Racing Vehicles Pixel Sprite Sheet.png`; the cone and
spilled-oil barrel come from `ref\Pixel Roadwork Sprite Sheet.png`.

Each contact with traffic or an on-road obstacle lights one **DMG**
segment. A cone tumbles away and costs 20 km/h. Oil and traffic cut speed
to a quarter. Hits shake and spin the car, with dust, skid marks, debris
and persistent rear damage. Cars explode in eight frames; a struck
motorcycle spins through an arc. Effects use interrupt ticks, not distance,
so they finish even at zero speed. The fifth hit ends the run. After the
animation or at the results screen, press **Space** to return to the grid.
Shoulder scenery stays outside the playable collision band.

The checkered START gantry, starter and lights mark the beginning of
each lap. Pass the FINISH gantry to loop straight into the next lap.
One shoulder at a time carries groups of up to three objects: repeated
turn arrows, roadworks, trees and bushes, or town lights and billboards.
Each race starts in daylight. Day, sunset, night and dawn each hold for
at least 20 seconds (1,004 refreshes), with a 16-step transition lasting
about five seconds between them. The cycle uses race time, not distance,
so it continues while parked. White highlights shift
from cool blue at dawn to pink at sunset. Both red and white dim at night.

The v6gel AY register writer is adapted for `ref\menu.ym` during loading,
countdown and results, and `ref\racing.ym` during play. Channel C mixes
engine pitch with percussion and switches to tire or impact noise.
Loading with music has been tested in v6emul, not on a physical FDC.

The fixed 256 x 64 dashboard starts at y=192. `PANEL.BIN` supplies the
two static overlay planes at boot. The instruments update at most once
every four refreshes (~12.5 Hz): speed (0..224 km/h), automatic gear,
a simulated RPM bar, lap, position, lap time, best lap and a schematic
circuit. Red is the player; the two white dots use the same positions
as the numbered cars on the road. The clock keeps running when parked.
Lap times use whole seconds, capped at 99. After lap three the game
shows the finishing position.

The build converts `src\skyline.png` into a 1,152-byte, one-bit skyline
with solid blue sky, white clouds and a dithered town. At boot, the CPU
copies it from `$D800` in `PATCH1.BIN` to `$8000`. A constant `$E000`
background selects blue and white, shared with the curbs. Clouds stay
fixed. Two 512-byte town strips in `PATCH2.BIN` provide four-pixel steps
up to 24 pixels either way by wrapping columns at the screen edge.
The town moves vertically with the horizon. Both axes share a single
copy, using stack reads when the PIT shows enough time before the IRQ.
Horizontal-only updates can wait for a less busy frame.

`src2\bake.py` compares the old and new road shapes **at build time**.
For each of 64 depths it handles four two-pixel alignments, both paint
states and all three widths. Same-depth, same-layout movement is bounded
to two pixels either way. The renderer remembers
the previous center and paint bit per row, plus the previous depth for
the 40 hill rows. Unchanged rows are skipped.
Normally the old and new keys select a sequence of calls to resident
`MVI M,nn` routines without reading VRAM. A depth or lane-count change
instead checks only the bytes that can differ for the new shape.
Both paths write only changed road bytes.

`PATCH0.BIN` through `PATCH7.BIN` each cover eight rows. Four banks per
disk map at `$A000..$DFFF`, so the road uses `$8000` and `$E000` for direct
screen writes. Each bank runs an unrolled eight-row loop with baked paint
offsets, keeping center, slope and slope increment in HL, DE and BC.
Each bank uses a 256-byte bias table and inline row dispatch to select
the transition from the previous and current center/paint keys.

The game uses relative travel and horizon height to look up contact
rows, then reads the projected road keys or predicts the remaining
centers from the same slope and curvature registers. Compiled traffic
sprites have seven sizes and shifts of 0, 2, 4 and 6 pixels.
`DRIVERS.BIN` maps at `$8000` on page 1 of the
second RAM disk for the overlay pass. `SHIFT2.BIN`, `SHIFT4.BIN` and
`SHIFT6.BIN` hold pre-shifted player poses at `$E000` on pages 1..3 of
that disk. During turns clear of traffic, one opaque pass replaces
both footprints.
While the beam is scanning, the CPU prepares the next steering, hill and
traffic state. PIT 2 schedules vehicles after 24, 40, 48 or 56 depths,
below the lowest car row (under 56 units of 128 ticks). Cars can also be drawn ahead of the beam
before the first road bank. The cars go into
`$A000` and `$C000`. The two overlay bits select transparent, white, red or
black independently of the underlying road. The player is masked over
traffic. Unchanged cars need no redraw. The remaining depths follow, with
the final eight scheduled after the next interrupt. There are no per-line
beam checks, so the road can still show a partially updated line.

The gantries use compiled word stores in `HILL0.BIN` and `HILL4.BIN`.
`HILL8.BIN` holds compact bitmap spin and dust frames.
`HILL9.BIN` holds masked explosions. At boot the loader saves the resident
program on disk 7 page 3, reuses part of RAM for the floppy directory and
sector buffers, then restores the game module before clearing video memory.
No floppy reads occur during play or restart. The renderer
borrows the stack for full sprite erases and changed profile records,
checking the PIT before disabling interrupts for each burst.

The route repeats every 128 steps (65,536 travel units, 1,024 paint
phases). After keyboard reads, port 3 applies a brief vertical shake to
the whole screen: ±1 pixel on grass entry, ±2 pixels decaying to ±1 on
impact. Otherwise it stays at 255. The horizon moves between
rows 122 and 130, the player stays at 162..183, and the road always ends
at 189. The renderer changes one crossing row between sky and grass
and caches the previous road keys by physical screen row. The audit
counts road stores relative to this grass baseline, excluding the separately
checked skyline and four-row vanishing point. The visible road spans 60..68
rows and narrows to two pixels. The distant 40 sampled rows skip or repeat
depths, retaining depth zero even at the summit. The crest shape holds steady
on steps when the town moves vertically. The valley shifts depths back
by up to seven samples.
The nearest 24 rows retain their original depth indices.

`HILL10.BIN` and `HILL11.BIN` hold early and late half-step profiles.
The vanishing point sweeps from x=68 to x=188. Its influence fades
toward the foreground, where steering controls the road position.
Curvature ranges from -10 to +10. The heading step compensates for
changes of curvature to smooth lateral motion at mid-distance.
`HILL0.BIN` through `HILL7.BIN` contain sparse refresh lists in
the `$8000` and `$E000` windows of disk one. Each list maps over
the opposite plane, leaving its destination directly writable.
Six more disks on ports `$20`, `$21`, `$40`, `$41`, `$80`, `$81`
provide 22 executable/data pages of 8 KiB each at `$8000..$9FFF`:

| Files | Contents |
| --- | --- |
| `EXTA.BIN` | Race logic, shared inverse depth tables, palettes, countdown and results |
| `EXTB.BIN`..`EXTQ.BIN` | Two masked drawing pages per vehicle or hazard |
| `EXTR.BIN` | Flag marshal |
| `EXTS.BIN`..`EXTU.BIN` | Signs, roadworks, trees, streetlights and shrubs |
| `EXTV.BIN` | Debris, rotating cones and airborne motorcycle |

`EDGEA.BIN`..`EDGEP.BIN` occupy the `$A000..$DFFF` windows of disks
2..5. Disk 6 uses the same windows for two pages per YM track.
The last page on disk 7 stores the pristine program for restart. Disk 2
page 0 caches the dashboard at `$E000`. Release and audit programs use
29,369 and 31,753 bytes of the 32,000-byte resident budget.

At 3 MHz, `road-profile` measured **47.075 fps** over 1,200 refreshes
with the accelerator held and steering corrections against drift.
72 refreshes had no completed render; no consecutive scanouts were
identical. The worst sampled completion interval was 39.6 ms. This is
below the two-disk version's 50.08 fps, on a different drive. To check
the original no-miss target, run
`.\.venv\env\Scripts\python.exe src2\test.py --profile --strict`.

`road-test` saves `loading.png`, `road.png`, `grid.png`, `bends.png`,
`race.png` and `crash.png` under `build`.
It checks all eight disks, road and overlay pixels, dashboard, overtaking,
lighting, music, five hits, motorcycle flight, restart and finishing first.
The separate instrumented build under `build\audit` compared 1,468
consecutive road deltas with actual changed bytes: 128.7 stores/frame
on average, 27..470, no redundant writes. Release omits store counting.

## Drive

- The starter waves a checkered flag on the road under **READY**. **Up** immediately
  starts the clock and accelerates as the starter clears the road and **GO** lights up.
  **Down** brakes. The finish lights turn from red to green at the line.
- **Left / Right** steer only while moving. Hold for nine ticks (about 180 ms) to show a sharper
  turn. Counter the outward drift on bends. Grass slows you.
- **Space** toggles low/high gear. Launch in low, steer left around the first
  car, then shift near 150 km/h. High gear tops out at 282 km/h.
- Hold **Up** and tap **Tab** for one of three two-second turbos, up to
  340 km/h. Wait for any boost or collision spin to end before tapping again. Launching
  and boosting kick up dust. Exhaust flames alternate each rendered frame.
- Each impact halves speed, cancels boost and costs one damage segment.
  The obstacle explodes in four frames from `ref\Retro Pixel Explosion Animation Sheet.png`
  while the player fishtails through dust for 24 ticks.
  Signs, stones, fences, bushes, race billboards, cones, tire stacks and
  roadside flags are scenery, not additional hazards.
  Passes earn 500 points in addition to the distance score. Empty the
  distance gauge before time or damage runs out. The gantry marks the finish;
  only **TIME OUT** and **WRECKED** need a title above **SPACE TO RESTART**.
  Press **Space** to race again.

## Reference and implementation

The local `ref\gameplay01.mp4` runs 66.3 seconds at 30 fps. The opening
shows steering at rest (disabled in the demo), then acceleration, a low/high shifter, striped
curbs, moving lane dashes, trees, barrels and traffic. At 46 seconds the
speed reads 282 km/h. The horizon and dashboard begin at approximately
49% and 74% of the image; the demo places them at rows 126 and 190 of 256.
The car stays near the bottom center while the road moves beneath it.

The build uses `src\skyline.png`, a 16-color crop of the supplied city
reference, and `ref\Pixel Art Sports Car Turning Sprite Sheet.png`.
The straight, 22.5-degree and 45-degree poses are filtered to sprite size;
right turns mirror left turns. Traffic uses two recolored straight poses.
The grass and asphalt are solid colors. The AY loop is generated locally.
This is a single sprint, not a frame-for-frame conversion. The skyline
is static, with one approaching obstacle at a time and simplified impacts.
Keyboard sampling and simulation use the nominal 50 Hz interrupt clock;
the renderer runs independently, averaging 14.73 fps on the v6emul drive below.

Lane dashes and striped curbs advance together using fractional travel,
at four paint steps per distance unit. Each step moves the foreground two
scanlines. At 160 km/h that gives about 125 scanlines per second, or 3.9
dash periods of 32 scanlines each. Each render advances at most seven of the sixteen
steps in a period so the stripes keep moving forward even at turbo speed.
This affects only the paint, not traffic, scoring or the race clock.

`src\game.c` runs the race. `src\main.asm` loads the floppy and integrates
the road centerline when steering position or curvature changes.
Each scanline selects one of four two-pixel offsets
and two paint phases. On port `$11`, bank 0 holds distant rows, bank 1 is the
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
compiled four-plane sprites and compressed AY streams. The second RAM disk
on port `$10` stores 15 player poses in `CARS.BIN` (bank 0) and traffic,
scenery, explosions and dust in `SCENE.BIN` (bank 1). `STREET.BIN` (bank 2)
holds four sizes of each new prop from `ref\Retro Racing Sprite Sheet Atlas.png`.
`GATES.BIN` (bank 3) holds precomposited skyline panels for the atlas signs
and seven poses from `ref\Retro Racing Flag Girl Sprite Sheet.png`.
The renderer streams panels straight to VRAM and copies moving actors'
position-independent drawing routines into main RAM only on pose changes,
before checking the beam. Separate flame slots avoid alternating cache misses.
The IRQ unmaps the sprite disk after stack repair and restores it after audio.
Dashboard columns share identical endings; unchanged values skip formatting.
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
| Second sprite disk, animated effects and roadside scenery | 15.11 | 198,577 |
| Animated starter, finish lights and extra street props | 14.73 | 203,640 |

Increasing stripe cadence changes more cached rows per render; stretching
the pattern instead has little effect on cost. The default build completed
353 renders in 1,200 refreshes, with 57 direct player draws and 27 direct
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