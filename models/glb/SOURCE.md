# Board and module GLBs

The real Atech models with their materials (black shells, PCBs, gold pins,
clear lids, the white 14-port board), the same release studio.atech.dev
draws. `acadagent/board_look.py` draws them in the 3D view, shifted onto the
library STLs by the offsets there, and at rest as studio shows them: blank
displays, the knob's lit sector not drawn, unlit white grid LEDs. The STLs
remain what every fit check measures.

## Board, USB-C and the modules with Atech CAD: renders release v1.15

`frame-2.glb` (14-port board), `usb-c.glb`, and button, led-grid,
temp-sensor, orientation-sensor, distance-sensor, dc-motor, screen, speaker,
knob, microphone, big-screen and camera are the files of
[`atechdotdev/atech-module-renders` release v1.15](https://github.com/atechdotdev/atech-module-renders/releases/tag/v1.15)
(asset `atech_module_glb.zip`, sha256
19cc1b36a9df7e6647ae14bec06a36d29724bea8f9cdd99c5643419372c5a8d3, folder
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

Changed against the files here before (v1.7, and v1.5 for the board and
USB-C), MEASURED 2026-12-02:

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

Not taken from the release: `micro-sd` (its header cannot be measured;
`NOT_IMPORTED` in `projects/import_simready.py` says why),
`motherboard-10port` (this app builds on the 14-port board) and `co2-sensor`
(see below).

## Derived modules (from the atech-module-simready dataset)

pir, scd40-air-quality, robot-arm, stepper-motor, soil-sensor, load-cell and
power-jack: Atech had no CAD of these modules when they were imported. The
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

**The CO2 sensor differs from studio.** Release v1.15 has Atech's own CAD of
it (`co2-sensor.glb`, 19.5 x 10.44 x 19.72 mm), and studio draws that. Here
`scd40_air_quality` is still the derived model (19.5 x 10.64 x 19.5 mm):
taking the real one means a new STL, a measured header and a new fit check
of every design that uses the module.

## Frame

Units: metres, +y up, footprint centre at the origin, the outer
(board-edge) face toward -z.

Licence: see LICENSE-models.md. The dataset publishes the same models
under CC BY 4.0.
