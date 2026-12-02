# Changelog

## Unreleased

### Added
- Linux PrusaSlicer configuration auto-detection now honours `$XDG_CONFIG_HOME` and
  checks the Flathub Flatpak directory (`~/.var/app/com.prusa3d.PrusaSlicer/config`).
- When several PrusaSlicer configuration directories exist, the most recently written
  `PrusaSlicer.ini` is used (with a note naming the others).
- CLI output and `--list-printers` report which PrusaSlicer configuration directory was read.
- `tests/conftest.py` isolates the test suite from the machine's PrusaSlicer presets, and
  end-to-end slicing tests support the Flathub Flatpak when present.

### Fixed
- Passing `--prusa-config-dir` or `PRUSA_SLICER_CONFIG_DIR` pointing at a folder without
  `PrusaSlicer.ini` now fails clearly instead of silently falling back to another
  installation or Bambu settings.

## v1.2.1 — 2026-11-11

### Fixed
- GUI: every conversion failed with `NameError: name 'bambu_settings' is not defined`.

## v1.2.0 — 2026-11-10

### Changed
- Default: the print and filament presets selected in PrusaSlicer are kept exactly;
  only the Bambu filament colours are applied, as tool colours. Previously the Bambu
  process and filament settings replaced them as project presets.
- GUI: the "Convert settings too" checkbox is now a three-way choice: keep my presets
  (default), use the Bambu settings, geometry only.
- Option schema regenerated from PrusaSlicer 2.9.7.

### Added
- `--bambu-settings`: translate the Bambu process and filament settings into project
  presets (the 1.1 behaviour). `--no-base-presets` implies it.

### Fixed
- Bambu settings on a Prusa printer switched ooze prevention off and purged at Bambu's
  volumetric speed, so XL tools parked hot and the wipe tower failed; both now follow the
  PrusaSlicer presets.

## v1.1.0 — 2026-11-09

### Added
- Print settings: layers, walls, shells, infill, supports, brim/skirt, seams, ironing,
  fuzzy skin, speeds, accelerations, widths, compensation, arc fitting, Arachne, prime tower.
- Filament settings per extruder: type, colour, temperatures (per Bambu plate type), flow,
  max volumetric speed, cooling, shrinkage, abrasive flag, retraction overrides, start/end G-code.
- Printer targeting: the printer selected in your PrusaSlicer by default; `--printer` takes an
  installed preset name, an exported `.ini`/`.3mf`, or `bambu` (Bambu printer as-is, for PCs
  without PrusaSlicer; the GUI warns before using it).
- Your selected print and filament presets fill in what Bambu has no setting for.
- Mapped tools get the Bambu filament colour (`--keep-tool-colours` to opt out).
- Per-object and per-part settings.
- Support, seam and fuzzy-skin painting.
- Editable text parts for PrusaSlicer's text tool (text, font, size, style, depth, surface mode).
- Colour changes, pauses, layer height ranges and variable layer height profiles.
- `--plates-as-beds`: all plates in one file on PrusaSlicer 2.9 beds.
- CLI: `--printer`, `--no-settings`, `--no-base-presets`, `--keep-tool-colours`,
  `--prusa-config-dir`, `--list-printers`; `--info` shows preset names.
- GUI: printer selector, settings and beds checkboxes, result log.
- Tests for config handling, presets, translation rules, plates and text, plus end-to-end
  slicing with PrusaSlicer's command line when installed.

### Changed
- Converting several plates writes one file per plate (`name_plateN.3mf`).
- Every part keeps its transform as PrusaSlicer volume matrix metadata.
- Bambu Studio 2.x nozzle-variant vectors are collapsed to the active variant.
- Every value is checked against PrusaSlicer's option schema; bad values are fixed or
  dropped with a note.

### Fixed
- Objects of plate 2 and later landed outside the print volume.
- Modifiers, negative volumes, support enforcers and blockers were printed as solid parts.
- Bambu's flush volumes were used as purge volumes and built a wipe tower hanging off the
  bed; PrusaSlicer's own purging is used, and the tower is moved forward if it would not fit.
- A project preset selected in PrusaSlicer left the output without the printer's own print
  and filament values; the printer's default profiles are used instead.

### Known limitations
- Toolpaths are not carried over; PrusaSlicer re-slices.
- No equivalent, dropped with a note: auto brim/brim ears (written as outer brim), XY hole
  compensation, timelapse, AMS mapping, pressure advance, Bambu machine G-code.
- `--plates-as-beds`: only plate 1's colour changes and wipe tower position; CLI cannot slice it.
- Multi-colour projects on a single-nozzle printer without MMU keep extruder assignments.
- Text: the font must be installed on the PrusaSlicer PC; text wrapped around a curved
  surface is re-projected when edited.
- Schema generated from PrusaSlicer 2.9.6; regenerate with `tools/gen_schema.py` for a new major.

## v1.0.0 — 2026-07-11

### Added
- Reads Bambu Studio / OrcaSlicer project files: referenced object files, component
  transforms, build items, plates, per-part extruders.
- Writes PrusaSlicer-native output: one merged mesh per object with `firstid`/`lastid`
  volumes, so part names and extruders survive import.
- Per-triangle painting, re-encoded when filament slots are renumbered.
- Filament mapping: sparse AMS slots compacted to sequential extruders; CLI and GUI ask
  how to map them (`--map`, `--keep-extruders` for scripts).
- Plate selection (`--plate 1`), `--info`, Tkinter GUI, standalone Windows exe.

### Known limitations
- Slicing not tested end to end; check the first converted file in preview.
- Object/volume settings beyond name and extruder are not carried over.
