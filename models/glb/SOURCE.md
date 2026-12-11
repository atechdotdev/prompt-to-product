# Board and module GLBs

The real Atech models with their materials (black shells, PCBs, gold pins,
clear lids, the white 14-port board), the same release studio.atech.dev
draws. `acadagent/board_look.py` draws them in the 3D view, shifted onto the
library STLs by the offsets there, and at rest as studio shows them: blank
displays, the knob's lit sector not drawn, unlit white grid LEDs. The STLs
remain what every fit check measures.

## Board, USB-C and the modules with Atech CAD: renders release v1.17

`frame-2.glb` (14-port board), `usb-c.glb`, and button, led-grid,
temp-sensor, orientation-sensor, distance-sensor, dc-motor, screen, speaker,
knob, microphone, big-screen, camera, micro-sd and co2-sensor are the files of
[`atechdotdev/atech-module-renders` release v1.17](https://github.com/atechdotdev/atech-module-renders/releases/tag/v1.17)
(asset `atech_module_glb.zip`, sha256
6ab39591c2f0879529940d04c44d76f2032fc3aed2781537fd9e8a1126970f81, folder
`atech_3d_pkg/glb_plain/`), copied unchanged by
`projects/vendor_renders.py`. `RELEASE.json` records the tag, the zip's
sha256 and each file's sha256, size and triangle count;
`python3 projects/vendor_renders.py --check` compares the files here with it.

Studio serves the same release (its `backend/p2p/assets/hw/models.json`
records the same zip sha256) in the `glb_meshopt` variant. `glb_plain` is the
same geometry and materials without meshopt compression, which
`board_look.py` does not decode.

One release, whole: never one model from one tag and another from the next.
To take a newer tag, set `TAG` and `ASSET_SHA256` in the script, compare the
new files' bounding boxes and `atech_ports.measure_board()` with the old
ones, and run it.

**Against studio, MEASURED 2026-12-11.** Studio serves 17 models of v1.17.
The 14 this library had (then recorded as v1.15) are byte-identical in
v1.17: v1.16 and v1.17 changed the 10-port board only. Two were missing
here and are taken now (`micro-sd`, `co2-sensor`). One is not taken:
`motherboard-10port` (this app builds on the 14-port board).

Changed against the files here before v1.15 (v1.7, and v1.5 for the board
and USB-C), MEASURED 2026-12-02:

- Every bounding box is equal to 0.01 mm, and `measure_board()` gives the
  same 14 ports and the same GLB-to-STL offset. No fit geometry changed.
- The 14-port board's top is white inside its black frame, with black port
  numbers (it was near-black). The dc-motor's shaft is steel (it shared the
  pins' gold).
- The displays carry twelve flipbook frames (`screen_f0`…`screen_f11`), the
  grid LEDs one material each (`led_0`…`led_8`, shipped lit in colours), the
  knob a lit ring sector (`ring_lit`). `board_look.py` draws all of these at
  rest.
- Normals and animations were corrected or added in several models; neither
  is read here.

## The meshes the fit checks measure (`models/stl/`)

A drawn model is a GLB; what every fit check measures is the module's STL.

- **From the atech-module-simready dataset** (`projects/import_simready.py`,
  `models/SIMREADY.json`): every module but the three below. The dataset
  was built from renders v1.7 and the shapes have not changed since.
- **Straight from the release GLB** (`projects/release_stl.py`,
  `models/RELEASE_STL.json`): `micro_sd_card` and `scd40_air_quality`
  (R1787). Neither is in the dataset as Atech CAD. The STL is every
  triangle of the GLB, in the library frame, with one change: these two
  models draw each 6-pin header as one closed body with its pins, which
  `atech_ports.measure_module_mesh()` cannot find a connector in, so the
  header and six pins of `temp_humidity.stl` are put on the cell centre in
  its place. MEASURED: the fused headers sit 0.07 mm (CO2) and 0.13 mm
  (microSD) along the row from where every other module's is, with tips
  0.08 and 0.23 mm short. With the standard header both seat, clear and
  slide in on every port and port pair the other modules do.
- **`usbc`**: the v1.5 STL (see `board_look.py`).

## Derived modules (from the atech-module-simready dataset)

pir, robot-arm, stepper-motor, soil-sensor, load-cell and power-jack: Atech
had no CAD of these modules when they were imported. The
[atech-module-simready](https://huggingface.co/datasets/atechdev/atech-module-simready)
dataset (Atech, CC BY 4.0), revision
`0ba167be220e32f61f1fdcada519a65fc7e366e0`, builds each from an Atech module
shell (button, temp-sensor or screen) plus placeholder parts, and
`projects/import_simready.py` wrote these GLBs from the dataset's own meshes:
plain float32 with no quantization, the shell's materials taken from its GLB
by name, and the MJCF colours for the placeholder parts. They are not Atech
CAD of these modules, and `presets.yaml` says so (`derived`).
`models/SIMREADY.json` records, per module, the dataset asset, its visual
source, and the sha256 of the STL and GLB here.

Studio draws none of these six. Of them only the soil sensor is a module a
new design may use (the other five are held, `agent_kit/atech_catalog.py`);
studio holds the soil sensor back for want of a model, and here it is
designed round this stand-in.

Until R1787 the CO2 sensor was a seventh: the dataset's stand-in (19.5 x
10.64 x 19.5 mm). It is Atech's own CAD now (19.5 x 10.44 x 19.72 mm, the
sensor's can 0.94 mm proud of the lid), as in studio.

## Frame

Units: metres, +y up, footprint centre at the origin, the outer
(board-edge) face toward -z.

Licence: see LICENSE-models.md. The dataset publishes the same models
under CC BY 4.0.
