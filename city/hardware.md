# Bring it to your city: building the hardware

> DRAFT 2026-11-21, not published. Items marked TODO(Mike) need an answer before this goes out.

This guide covers what to buy, how to wire it, how to power it and how to put it in a frame. It also covers the one problem that catches every new builder: LED panels that look identical but are wired differently. When you finish, you will be able to build a tracker, test its colours properly, and know which firmware build matches it.

## The parts

Every tracker is one controller board driving a chain of HUB75 LED matrix panels.

| Part | Qty | Notes |
|---|---|---|
| Adafruit Matrix Portal S3 (ESP32-S3) | 1 | The firmware is built for this board. The older Matrix Portal M4 is **not** supported. It also carries the accelerometer used for automatic orientation. |
| HUB75 LED panels | 2 to 4 | See "Layouts" below. Buy every panel for a batch from **one listing, in one order**. |
| Panel power cable and 2x8 ribbon (IDC) cable | come with the panels | |
| M3 x 8 mm machine screws | 12 for a 2x1 | Hardware-store screws are fine. |
| USB-C power supply | 1 | 5 V / 2 A is upstream's recommendation for a 2x1. ETR's listing ships no mains adapter and says any standard USB-C charger works. See "Power". |
| USB-C cable | 1 | A right-angle plug helps on a wall. |
| 3D-printed frame | 1 | See "Enclosure". |

Upstream's build guide recommends buying P2.5 panels straight from the manufacturer (Waveshare RGB-Matrix-P2.5-64x32) rather than clones, because clones often differ in ways the listing does not tell you. TODO(Mike): name the panel supplier ETR has used for its group buys, if you want other orgs to use it.

## Layouts

Panel geometry is compiled into the firmware, so **each layout is its own build ("hardware model")**. Flash the build that matches the panels, or the picture will be wrong.

| Model | Panels | Pixels | Firmware file | Status (2026-11-21) |
|---|---|---|---|---|
| `p25-2x1` | two P2.5 64x32 side by side (each 160 x 80 mm) | 128 x 32, 3 rows of departures | `transit-tracker.yaml` | Released, on the update channel |
| `p25-2x1`, double-sided | four P2.5 panels, the two faces wired in parallel off one ribbon | 128 x 32 per face | `transit-tracker.yaml` | Released. The controller sees one 2x1, so it runs the plain 2x1 build. |
| `p25-2x2` | four P2.5 64x32, two wide and two tall | 128 x 64, 5 rows | `transit-tracker-p25-2x2.yaml` | Bench only |
| `p2-128x64` | one P2 128x64 board (256 x 128 mm) | 128 x 64, 5 rows | `transit-tracker-p2-128x64.yaml` | Bench. Planned to join the channel in a later release. |
| `p2-192x64` | one P2 128x64 + one P2 64x64 (128 x 128 mm), butted into a 384 x 128 mm strip | 192 x 64, 5 rows | `transit-tracker-p2.yaml` | Bench. Needs the colour swizzle below. |

A 2x3 layout existed in an older generation of builds but has no build in the current firmware. TODO(Mike): is a 2x3 planned, and for which panels?

### P2 vs P2.5

- **P2.5** (2.5 mm pixel pitch) 64x32 panels are what the original 2x1 uses. Two make a sign about 320 x 80 mm.
- **P2** (2 mm pitch) panels pack more pixels into a board. The ones ETR tested were 128x64 and 64x64 modules, 1/32 scan, HUB75E, 5 V.
- Taller panels (64 pixels) give **5 rows**, not 6. Six rows clip the tail of a lowercase `j` with the current font, and ETR treats 5 as a hard limit, not a taste call.
- More pixels on the same clock means a slower refresh, which shows as flicker. The lever is colour **bit depth**, not the clock: the 192x64 strip runs 5-bit colour at about 162 Hz, where 8-bit would be about 40 Hz. The 2x2 uses 6-bit. If you add a model, read the refresh rate in the boot log.
- The bigger P2 frame hides more of the panel behind its ledge in pixels: a ledge that hides 3 pixel rows on a P4 panel hides 6 on a P2.

## Assembly (2x1)

From upstream's build guide, which has photos:

1. Screw the panel power cable to the Matrix Portal's power terminals: **red to +5V, black to GND.** Remove the protective tape from the terminal standoffs first.
2. Press the Matrix Portal onto the 2x8 input connector on the back of the first panel. It may not sit fully flush because of a plastic nub. Do not force it.
3. Connect the power cable to both panels, black wires toward "GND", red toward "+5V". Coil and tie the spare length.
4. Connect the first panel's output to the second panel's input with the 2x8 ribbon. **The arrows on both panels must point the same way.**
5. Power it from USB-C. Out of the box the board runs single-panel demo firmware, so a strange picture is normal until you flash it ([install.md](install.md)).

If nothing lights: check the terminal screws are tight, red and black are on the right terminals, and the power plugs are the right way round on both panels.

### 2x2 wiring

The 2x2 is a serpentine chain: controller, then top-left, top-right, ribbon down the right edge, bottom-right, bottom-left. **The top row is mounted rotated 180 degrees**, the bottom row upright like a 2x1. The Matrix Portal rides on the rotated top-left panel, so the 2x2 build swaps the accelerometer's "upright" and "upside down" readings for you.

### P2 mixed chain (192x64)

Chain order matters. The colour fix below is applied to a range of columns, and swapping which board is first in the chain moves those columns. ETR's strip had its order flipped once during a move and the small board's colours went wrong until the setting was changed.

## There is no standard for HUB75 pinning

**Read this before you debug anything else.** HUB75 panels have six colour data lines (R1, G1, B1 for the top half of the rows, R2, G2, B2 for the bottom half) and nothing forces a maker to wire them in the same order. ETR has seen two panels **from the same listing** disagree with each other. A panel's model number and photo tell you nothing.

What a pinning mismatch looks like:

- **Colours swapped.** White text looks right (white survives any swap), but coloured route badges come out wrong: navy shows as cyan, yellow as lavender, orange as blue-violet.
- **One half of the panel wrong.** The top and bottom halves of a 64-row panel use separate data lines, so they can be permuted differently.
- **Garbled rows, pixels offset by a column, or half the display dark.** Upstream's build guide shows examples from clone panels. TODO(Mike): which garbled-row faults has ETR actually seen, and what fixed each one (E pin, scan setting, clock, a different panel)?

### First, the controller's own swap

The firmware swaps green and blue on every build (`g1_pin: 40`, `b1_pin: 41`, `g2_pin: 37`, `b2_pin: 39` in `transit-tracker.yaml`). The upstream comment there blames "the 64x32 panel hardware". **That is wrong.** The P2.5 panel, two P2 modules and P4 panels all needed it, so the cause is the Matrix Portal S3's board preset in the display driver, not any panel. Keep that swap for every panel on this controller, and do not "fix" it again when a new panel looks off.

### Then, read the panel's order off the hardware

Use a stripe test, not guesswork:

- Draw **horizontal stripes across the full width**: red, green, blue, **white**, then the same four again lower down. Every panel in the chain then shows every colour, so chain order does not matter. (Vertical bands are a trap: reading them requires knowing which columns land on which panel, which is the thing you are testing.)
- **White is your control.** If white is not white, the fault is not a colour swap at all. Look at power and wiring instead.
- **Repeat the four colours in both halves** of a 64-row panel, because the two halves can be wired differently.
- **Write down what each sent colour became.** One colour is not enough: "green shows red" fits both a two-colour swap and a three-way rotation, and they need different fixes.

The firmware repo has a ready-made test, `firmware/p2-colourtest.yaml`, written for the 192x64 strip. TODO(Mike): add a stripe test sized for a 2x1 and a 2x2, or explain how to adapt the geometry in the existing one.

A quick check without a test pattern: take a route's colour from your route styles, apply the swap you suspect, and see if it predicts the colour on the glass.

### Fixing it

**Every panel in the chain wrong the same way:** change the pin mapping in your model's YAML. The `r1_pin`, `g1_pin`, `b1_pin`, `r2_pin`, `g2_pin`, `b2_pin` settings decide which board pin drives which colour line, so any order can be fixed this way, including a three-way rotation. A three-way rotation cannot be fixed by swapping two wires, but it can be fixed in the pin mapping.

**Panels on one chain disagree with each other:** the pin mapping cannot help, because chained panels share the same six data lines. ETR's firmware carries a modified copy of the display driver (`esphome-transit-tracker/components/hub75`) with a per-column **channel swizzle**:

```yaml
display:
  - id: !extend matrix
    swizzle_from_x: 0      # first column of the odd panel
    swizzle_to_x: 64       # end column, exclusive (leave out = to the right edge)
    swizzle_order: BRG     # RGB, BRG or GBR
```

- `BRG` sends the driver (blue, red, green) in place of (red, green, blue). That undoes a panel that shows sent-red as blue, sent-green as red and sent-blue as green, which is what ETR's 64x64 P2 board did next to its 128x64 board.
- Only the three rotations are available (`RGB`, `BRG`, `GBR`). A panel that swaps just two colours relative to its neighbour cannot be fixed with the swizzle. TODO(Mike): confirm, and say whether a transposition option is wanted.
- The build refuses `swizzle_from_x` without `swizzle_order`, and `swizzle_to_x` that is not greater than `swizzle_from_x`.
- The columns are **chain-order dependent**. If the boards are re-cabled in the other order, the column range moves.

**The real fix is buying right.** For a build party, buy every panel from one listing in one order and test one before the rest arrive, so the whole batch runs off one wiring diagram and one build.

## Power

- Power goes in through the Matrix Portal's USB-C port, and the board feeds the panels through the screw terminals.
- 5 V / 2 A is upstream's figure for a 2x1. A double-sided 2x1 lights four panels from the same supply, roughly double what a single-sided sign was sized for. TODO(Mike): measured current draw for a 2x1, a double-sided 2x1, a 2x2 and a P2 board at full brightness, and the supply ETR recommends for each.
- **Flicker that survives firmware changes is often power.** On ETR's P2 strip the last of the flicker turned out to be a power problem, not a driver setting. Check the supply and the cable before tuning firmware.
- If a display flickers or ghosts on a double-sided sign, suspect signal integrity or power before firmware: shorten the ribbon, and do not raise the brightness.

## Enclosure and 3D prints

- **Upstream's standard frame** prints in two identical halves, one per panel, screwed together. It needs a printer with at least 30 x 115 x 210 mm of build volume. Print it on its side, no supports. PLA is fine indoors. The electronics are not weatherproof, so do not mount a tracker outdoors.
- **ETR's frames** (residential one-piece frame and others) and slicer settings for Bambu A1, X2D and Prusa printers are published on ETR's development site under "Print a frame". TODO(Mike): link, and say which ETR frame you recommend to other cities and under what licence the print files are shared.
- **Your own logo on the frame:** ETR has designed (not yet printed) a variant of its frame carrying another group's logo. TODO(Mike): say whether other orgs can ask for a variant, and what artwork you need from them (vector logo).

Print lessons from ETR's runs:

- **Fit-check one frame against a real panel before anyone prints ten.**
- **One filament batch for the whole run.** Same brand, same colour, ideally one order. Mixed spools show when the frames sit in a row.
- If volunteers print, quote work in **frame halves (parts), not plates**, because a plate on one printer is not a plate on another.
- Small raised text prints as two outlines with a gap on Bambu's default "classic" wall generator. Use Arachne.
- A screw hole that breaks into a bridged ceiling prints as spaghetti. Give it a thin sacrificial cap and poke it out after.
- One failed part on a full plate can cost the whole plate. Check there is enough filament before each long plate.

## Before it leaves your bench

- Flash the build for **this** model ([install.md](install.md)).
- Run the stripe test, or at least check a few coloured route badges against the route colours.
- Check text rows are not clipped (a lowercase `j` on the bottom row is the tell) and the display does not flicker.
- Power-cycle it at the wall and confirm it comes back with its settings.

See also: [adopt.md](adopt.md), [install.md](install.md), [fleet.md](fleet.md).
