# The modules: one place (R1787)

Everything this app knows about an Atech module is in this folder, and
nowhere else in the code. `agent_kit/atech_records.py` reads the records and
`agent_kit/atech_catalog.py` joins them with what Atech's own sources say;
every other file asks one of the two.

Julius, 2026-12-11: "We should definitely define the information about each
module in one place (in a reasonable config format such that it can be read
programmatically where needed). For the most part we should vendor from
atech_docs [...]. Usage information like what each module can be useful for
can be defined here for now and for each such instance we can discuss if it
should be added to an appropriate place in atech_docs instead."

## What is here, and who writes it

| | Written by | What |
|---|---|---|
| `<name>.toml` | a person, here | One record per module: what Atech's own sources do not say. `<name>` is the module library's name (`models/presets.yaml`). |
| `_order.toml` | a person, here | The order between modules (the sheet's list, which module's words are tried first). The one thing that is not a fact of one module. |
| `atech_docs/` | `tools/vendor_atech.py` | Copies from atech_docs: Atech's page of each available module here (`modules/`), the 14-port board's (`boards/`), the drivers (`firmware/`), and `MANIFEST.json` (the commit, a sha256 per file, how much was left out and why). **Never edited here.** |
| `atech_vendor.json` | `tools/vendor_atech.py` | Per module: is it available (atech_docs), has the SDK firmware for it, its page, is the SDK's driver atech_docs' driver. |
| `atech_sdk_catalog.json` | `tools/vendor_atech.py` | The Atech SDK's catalog at one release: each module's firmware, events and actions. |

The 3D shape of a module is not here. It is in the module library
(`models/`): the meshes, and `models/presets.yaml` with each mesh's file,
size and faces. That library has its own licence and its own tools
(`projects/vendor_renders.py`, `projects/release_stl.py`,
`projects/import_simready.py`).

    python3 tools/vendor_atech.py            # bring atech_docs and the SDK in again
    python3 tools/vendor_atech.py --check    # has either moved?
    python3 addon/AcadAgent/acadagent/agent_kit/atech_catalog.py              # is all of it sound?
    python3 addon/AcadAgent/acadagent/agent_kit/atech_catalog.py --cards      # what the planner is told
    python3 addon/AcadAgent/acadagent/agent_kit/atech_catalog.py --reference  # rewrite ATECH_PRODUCTS.md's table

## A record

TOML, read with Python's own `tomllib` (3.11 and newer): the tests that run
without FreeCAD have no YAML reader. A key that is not in the list below is
refused (`atech_records.record_problems()`), so a mistyped key cannot become
a fact nobody reads. Leave a key out when there is nothing to say.

| Key | What it says | Read by |
|---|---|---|
| `name` | Its plain name, as a person is shown it | the New project sheet (`p2p_setup`), the planner |
| `label` | Its name in the module library (`presets.yaml` `display_name`) | the electrical sheets |
| `phrase` | How a sentence names one ("a distance sensor") | the brief |
| `hold` | A reason of this app's own not to offer it, as one sentence | `atech_catalog.reasons` |
| `atech.docs` | The id of its page in atech_docs. Absent: atech_docs has no such module | `tools/vendor_atech.py` |
| `atech.sdk` | Its id in the Atech SDK. Absent: no firmware entry | `atech_firmware` |
| `atech.instance` | What the firmware calls the first one (`btn`, then `btn2`) | `atech_firmware`, `p2p_accept` |
| `atech.shop`, `shop_name`, `coming_soon` | Its page on atech.dev | `shop` |
| `use.needs` | What it needs from the product round it | the planner |
| `use.does` | What to reach for it for, **instead of** the "Reach for it" paragraph of Atech's page. Only where the page says nothing, or something that is not so here; a comment above it says why | the planner |
| `use.limits` | What it cannot do that a planner might expect | the planner |
| `words.asks`, `words.not` | Words in a prompt that ask for it; words that look like it and are not | the brief |
| `words.when`, `words.then` | Words that make it a behaviour's trigger; its action | the brief |
| `electrical.*` | Chip, signal, I2C addresses, what each line carries, a quote of the SDK's own words, peak current | the electrical sheets |
| `check.*` | How `./check` judges it: the kind of opening it needs, the least of it that must be open, what a sealed one is called | `atech_geom` |
| `plan.shaft`, `plan.ports` | It has a shaft a joint can drive; its ports when the SDK catalog has no entry | the plan check |
| `mount.*` | Its row of the mounting table in `reference/ATECH_PRODUCTS.md` (measured: size, working face, what must be exposed, the opening) | the building agent |
| `test.do`, `test.expect` | How to try it on the built product | the QA sheet |
| `manual.what`, `trouble`, `fix` | Its lines in the product's manual | the manual |
| `model.glb`, `cells`, `offset` | Its drawn model in `models/glb/` and how that sits on its mesh | `board_look` |
| `model.sprite`, `model.sim` | Its studio sprite; what the simulation treats it as | the board picture, `simulate` |

## What Atech's page gives, so it is not written here

`atech_catalog.describe(name)` reads the Overview of the module's page:
its first paragraph (what the module is) and its "Reach for it ..."
paragraph (what to use it for, and what to use instead). The planner is
given both, and `use.needs` from the record. The agent that writes the
firmware gets the page itself in its workspace
(`reference/MODULE_<name>.md`: the C++ class, usage notes, examples).

## Adding a module

1. Its shape: `models/` (see `models/glb/SOURCE.md`).
2. Its record: `<name>.toml` here, and its name in `_order.toml`.
3. `python3 tools/vendor_atech.py` (its page and facts), then
   `python3 .../atech_catalog.py --reference` if it has a `[mount]` table.
4. The tests: `tests/test_modules_r1787.py`, `tests/test_catalog_r1785.py`.

It is offered to a new design when atech_docs says it is available, the SDK
release has firmware for it, and the library has its shape.

## The copies in `atech_docs/`: whose they are

They are Atech's, copied from a private repository with Julius's word
(2026-12-11): "the firmware and md files there is fine to copy over, the
SDK and Studio already does that". Three limits keep the copy from growing
past that (in `tools/vendor_atech.py`): pages only of modules that have a
record here and that atech_docs marks available; internal blocks taken out
with atech_docs' own filter, and no page that still says "internal:"; a
driver only when it is, byte for byte, a file the public Atech SDK release
ships. What was left in atech_docs is counted in the manifest, not named.

Two things are **not settled** and are Julius's to say:

- The pages still carry atech_docs' own first line, `visibility: internal`.
  atech_docs' rule (its `PUBLISHING.md`) is that a page is published only
  once it is marked `public` there.
- No licence is stated for them. The drivers are the Atech SDK's own files,
  and the SDK is MIT; atech_docs states no licence for its pages; this
  repository's `LICENSE` speaks of the application code.

## What is still logic, not a record

How a behaviour becomes firmware code (`p2p_behave.py`) and the special
cases of the opening check (`atech_geom.py`: the screen's lit area, the
distance sensor's aperture) name modules in code. They are rules with
numbers measured for one module each; they read the record where it has the
fact.
