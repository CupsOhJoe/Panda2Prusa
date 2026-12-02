"""Minimal Tkinter GUI: python -m panda2prusa.gui

It inspects the file first (producer, plates, filaments, settings), lets you pick
which plate(s) to convert and which PrusaSlicer printer profile the converted
settings should target, asks how to map the filaments, and reports what was written.
"""

from __future__ import annotations

import os
import sys
import threading
import traceback
from tkinter import (
    Tk,
    Toplevel,
    TclError,
    StringVar,
    BooleanVar,
    Label,
    Button,
    Checkbutton,
    Entry,
    Frame,
    filedialog,
    messagebox,
    END,
    Text,
    DISABLED,
    NORMAL,
)
from tkinter import Radiobutton, ttk

from .convert import (
    MAX_EXTRUDER,
    PLATES_BEDS,
    PLATES_SPLIT,
    PRINTER_AUTO,
    PRINTER_BAMBU,
    convert_file,
    current_printer,
    describe,
    filament_label,
    installed_printers,
    suggest_extruder_map,
    used_filaments,
)

_AUTO_LABEL = "Auto: printer currently selected in PrusaSlicer"
_BAMBU_LABEL = "Bambu Lab printer as-is (only if PrusaSlicer is not installed)"
_BROWSE_LABEL = "Browse for an exported .ini / PrusaSlicer .3mf…"
# Tk's own file dialog (Linux and other X11 systems) globs case-sensitively; give it
# character classes. Windows and macOS use native dialogs that ignore case already.
if sys.platform.startswith(("win", "darwin")):
    _3MF, _INI = "*.3mf", "*.ini"
else:
    _3MF, _INI = "*.[3][mM][fF]", "*.[iI][nN][iI]"
_3MF_TYPES = [("3mf files", _3MF)]
_PROFILE_TYPES = [("PrusaSlicer config / project", f"{_INI} {_3MF}"), ("All files", "*")]


def _center_on_screen(win, min_w: int = 0, min_h: int = 0) -> None:
    """Place a window in the middle of the monitor."""
    win.update_idletasks()
    w = max(win.winfo_reqwidth(), min_w)
    h = max(win.winfo_reqheight(), min_h)
    x = (win.winfo_screenwidth() - w) // 2
    y = (win.winfo_screenheight() - h) // 2
    win.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")


class App:
    def __init__(self, master: Tk):
        self.master = master
        master.title("Panda2Prusa - Bambu to Prusa 3mf converter")
        master.minsize(620, 460)

        self.input_var = StringVar()
        self.output_var = StringVar()
        self.plate_var = StringVar(value="all")
        self.beds_var = BooleanVar(value=False)
        self.settings_var = StringVar(value="presets")  # presets | bambu | none
        self.printer_var = StringVar()
        self.running = False
        self.closing = False
        self.mapping: Toplevel | None = None
        self.loaded_input = ""
        master.protocol("WM_DELETE_WINDOW", self._close)

        row = 0
        Label(master, text="Input Bambu / Orca .3mf:").grid(row=row, column=0, sticky="w", padx=8, pady=(10, 2))
        row += 1
        Entry(master, textvariable=self.input_var, width=60).grid(row=row, column=0, padx=8, sticky="we")
        Button(master, text="Browse…", command=self.pick_input).grid(row=row, column=1, padx=(4, 8))
        row += 1
        Label(master, text="Output Prusa .3mf:").grid(row=row, column=0, sticky="w", padx=8, pady=(8, 2))
        row += 1
        Entry(master, textvariable=self.output_var, width=60).grid(row=row, column=0, padx=8, sticky="we")
        Button(master, text="Browse…", command=self.pick_output).grid(row=row, column=1, padx=(4, 8))
        row += 1
        Label(master, text="Plates (e.g. 'all' or '1' or '1,2'):").grid(row=row, column=0, sticky="w", padx=8, pady=(8, 2))
        row += 1
        plate_row = Frame(master)
        plate_row.grid(row=row, column=0, columnspan=2, padx=8, sticky="w")
        Entry(plate_row, textvariable=self.plate_var, width=20).pack(side="left")
        Checkbutton(
            plate_row,
            text="All plates in one file on separate beds (PrusaSlicer 2.9+); default: one file per plate",
            variable=self.beds_var,
        ).pack(side="left", padx=(12, 0))
        row += 1
        Label(master, text="Settings:").grid(row=row, column=0, sticky="w", padx=8, pady=(8, 2))
        for value, text in (
            ("presets", "Keep my PrusaSlicer print and filament presets; bring over the Bambu colours, "
                        "extruders, painting, text, per-part settings and colour changes (recommended)"),
            ("bambu", "Use the Bambu process and filament settings as project presets"),
            ("none", "Geometry only (no slicer settings)"),
        ):
            row += 1
            Radiobutton(
                master, text=text, value=value, variable=self.settings_var, command=self._toggle_settings,
                wraplength=560, justify="left",
            ).grid(row=row, column=0, columnspan=2, sticky="w", padx=8)
        row += 1
        Label(master, text="Target PrusaSlicer printer profile:").grid(row=row, column=0, sticky="w", padx=8, pady=(4, 2))
        row += 1
        self.printer_box = ttk.Combobox(master, textvariable=self.printer_var, state="readonly", width=58)
        self.printer_box.grid(row=row, column=0, padx=8, sticky="we")
        self.printer_box.bind("<<ComboboxSelected>>", self._printer_selected)
        self._fill_printers()
        row += 1
        self.convert_button = Button(master, text="Convert", command=self.convert, height=2)
        self.convert_button.grid(
            row=row, column=0, columnspan=2, padx=8, pady=8, sticky="we"
        )
        row += 1
        self.log = Text(master, height=12, wrap="word", state=DISABLED)
        self.log.grid(row=row, column=0, columnspan=2, padx=8, pady=(0, 10), sticky="nsew")
        master.grid_columnconfigure(0, weight=1)
        master.grid_rowconfigure(row, weight=1)
        _center_on_screen(master, 620, 460)

    # -- helpers --------------------------------------------------------------
    def _log(self, msg: str) -> None:
        self.log.config(state=NORMAL)
        self.log.insert(END, msg + "\n")
        self.log.see(END)
        self.log.config(state=DISABLED)

    def _fill_printers(self) -> None:
        values = []
        cur = current_printer()
        self.prusa_installed = bool(cur)
        if cur:
            values.append(f"{_AUTO_LABEL} ({cur})")
        try:
            names = installed_printers()
        except Exception:
            names = []
        values.extend(names)
        values.append(_BAMBU_LABEL)
        values.append(_BROWSE_LABEL)
        self.printer_box["values"] = values
        self.printer_var.set(values[0])
        self._printer_choice = values[0]

    def _toggle_settings(self) -> None:
        self.printer_box.config(state="readonly" if self.settings_var.get() != "none" else "disabled")

    def _printer_selected(self, _event=None) -> None:
        if self.printer_var.get() == _BAMBU_LABEL and self.prusa_installed:
            keep = messagebox.askyesno(
                "Bambu printer profile",
                "This keeps the Bambu Lab printer profile in the converted file: Bambu bed size, "
                "all filaments through one nozzle with an MMU-style purge tower, generic start/end "
                "G-code.\n\n"
                "It will not print correctly on your Prusa as-is. It is meant for PCs without "
                "PrusaSlicer, where the printer is switched after opening the file.\n\n"
                "PrusaSlicer is installed here, so 'Auto' (your current printer) or a printer from "
                "the list gives a file that is ready to slice.\n\n"
                "Use the Bambu printer profile anyway?",
                icon="warning",
            )
            if keep:
                self._printer_choice = _BAMBU_LABEL
            else:
                self.printer_var.set(self._printer_choice)
            return
        if self.printer_var.get() == _BROWSE_LABEL:
            path = filedialog.askopenfilename(
                title="PrusaSlicer printer profile",
                filetypes=_PROFILE_TYPES,
            )
            if path:
                values = list(self.printer_box["values"])
                label = f"File: {path}"
                if label not in values:
                    values.insert(len(values) - 1, label)
                    self.printer_box["values"] = values
                self.printer_var.set(label)
                self._printer_choice = label
            else:
                self.printer_var.set(self._printer_choice)
            return
        self._printer_choice = self.printer_var.get()

    def _printer_spec(self) -> str:
        choice = self.printer_var.get()
        if choice.startswith(_AUTO_LABEL):
            return PRINTER_AUTO
        if choice == _BAMBU_LABEL:
            return PRINTER_BAMBU
        if choice.startswith("File: "):
            return choice[len("File: "):]
        return choice

    def pick_input(self) -> None:
        path = filedialog.askopenfilename(filetypes=_3MF_TYPES)
        if path:
            self.load_input(path)

    def load_input(self, path: str) -> None:
        default_old = os.path.splitext(self.loaded_input)[0] + "_prusa.3mf" if self.loaded_input else ""
        default_new = os.path.splitext(path)[0] + "_prusa.3mf"
        if not self.output_var.get() or (default_old and self.output_var.get() == default_old):
            self.output_var.set(default_new)
        self.input_var.set(path)
        self.loaded_input = path
        try:
            project = describe(path)
            plates = project.plate_ids or ["(single)"]
            self._log(f"Loaded: {os.path.basename(path)}")
            self._log(f"  producer: {project.producer or 'unknown'}")
            self._log(f"  plates:   {', '.join(str(p) for p in plates)}")
            used = used_filaments(project)
            if used:
                self._log(f"  filaments: {', '.join(filament_label(project, f) for f in used)}")
            cfg = project.config
            if cfg:
                self._log(
                    f"  settings: {cfg.scalar('print_settings_id') or '?'} on "
                    f"{cfg.scalar('printer_settings_id') or '?'}"
                )
            else:
                self._log("  settings: none in file")
        except Exception as exc:
            self._log(f"  could not inspect: {exc}")

    def pick_output(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".3mf", filetypes=_3MF_TYPES)
        if path:
            self.output_var.set(path)

    def convert(self) -> None:
        if self.mapping is not None:
            self.mapping.lift()
            self.mapping.focus_set()
            return
        if self.running:
            return
        if self.input_var.get() and self.input_var.get() != self.loaded_input:
            self.load_input(self.input_var.get())
        inp, outp = self.input_var.get(), self.output_var.get()
        if not inp or not outp:
            messagebox.showwarning("Missing paths", "Choose both an input and an output file.")
            return
        plates = None
        pv = self.plate_var.get().strip().lower()
        if pv and pv != "all":
            try:
                plates = [int(p) for p in pv.replace(",", " ").split()]
                if not plates or any(p < 1 for p in plates):
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Bad plate", "Plates must be 'all' or numbers like 1 or 1,2.")
                return
        try:
            project = describe(inp)
        except Exception as exc:
            messagebox.showerror("Cannot read file", str(exc))
            return
        used = used_filaments(project)
        if len(used) > 1 or used not in ([], [1]):
            self._ask_mapping(project, used, inp, outp, plates)
        else:
            self._start(inp, outp, plates, None)

    def _ask_mapping(self, project, used, inp, outp, plates) -> None:
        """This file has N colors — ask how to map them to Prusa extruders."""
        dlg = Toplevel(self.master)
        self.mapping = dlg
        dlg.bind("<Destroy>", lambda e: setattr(self, "mapping", None) if e.widget is dlg else None)
        dlg.title("Filament mapping")
        dlg.transient(self.master)
        dlg.grab_set()
        Label(
            dlg,
            text=(
                f"This file uses {len(used)} filament(s).\n"
                "Choose the Prusa extruder/tool for each (e.g. a two-tool XL has 1 and 2):"
            ),
            justify="left",
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(10, 6))

        suggestion = suggest_extruder_map(used)
        entries: dict = {}
        for i, f in enumerate(used, start=1):
            row = Frame(dlg)
            row.grid(row=i, column=0, columnspan=2, sticky="w", padx=10, pady=2)
            color = None
            if 0 < f <= len(project.filament_colors):
                c = project.filament_colors[f - 1]
                color = c[:7] if c.startswith("#") and len(c) >= 7 else None
            sw = Label(row, text="    ", relief="solid", bd=1)
            if color:
                try:
                    sw.config(bg=color)
                except Exception:
                    pass
            sw.pack(side="left", padx=(0, 6))
            Label(row, text=f"Bambu filament {filament_label(project, f)}  →  extruder").pack(side="left")
            e = Entry(row, width=4)
            e.insert(0, str(suggestion[f]))
            e.pack(side="left", padx=(6, 0))
            entries[f] = e

        def start_with(mapping) -> None:
            dlg.destroy()
            self._start(inp, outp, plates, mapping)

        def ok() -> None:
            try:
                mapping = {f: int(e.get()) for f, e in entries.items()}
                if any(not 1 <= v <= MAX_EXTRUDER for v in mapping.values()):
                    raise ValueError
            except ValueError:
                messagebox.showwarning(
                    "Bad mapping",
                    f"Extruder numbers must be whole numbers from 1 to {MAX_EXTRUDER}.",
                    parent=dlg,
                )
                return
            start_with(mapping)

        btns = Frame(dlg)
        btns.grid(row=len(used) + 1, column=0, columnspan=2, pady=10, padx=10, sticky="we")
        Button(btns, text="Convert", command=ok, width=12).pack(side="left")
        Button(btns, text="Keep original numbers", command=lambda: start_with({})).pack(side="left", padx=6)
        Button(btns, text="Cancel", command=dlg.destroy).pack(side="right")
        dlg.bind("<Return>", lambda _e: ok())
        dlg.bind("<Escape>", lambda _e: dlg.destroy())
        _center_on_screen(dlg)

    def _start(self, inp, outp, plates, extruder_map) -> None:
        if self.running:
            return
        self._set_busy(True)
        self._log(f"Converting → {os.path.basename(outp)} …")
        settings_mode = self.settings_var.get()
        settings = settings_mode != "none"
        bambu_settings = settings_mode == "bambu"
        printer = self._printer_spec()
        layout = PLATES_BEDS if self.beds_var.get() else PLATES_SPLIT
        try:
            threading.Thread(
                target=self._run,
                args=(inp, outp, plates, extruder_map, settings, bambu_settings, printer, layout),
                daemon=True,
            ).start()
        except Exception:
            self._finished("ERROR:\n" + traceback.format_exc())

    def _run(self, inp, outp, plates, extruder_map, settings, bambu_settings, printer, layout) -> None:
        try:
            result = convert_file(
                inp, outp, plates=plates, extruder_map=extruder_map, settings=settings,
                bambu_settings=bambu_settings, printer=printer, plate_layout=layout,
            )
            s = result.stats
            lines = [
                f"Done. {s.objects_written} objects, {s.volumes_written} volumes, "
                f"{s.build_items_written} build items, {s.painted_triangles} painted triangles."
            ]
            if len(result.outputs) > 1:
                lines.append("  Written: " + ", ".join(os.path.basename(p) for p in result.outputs))
            elif s.beds_used > 1:
                lines.append(f"  {s.beds_used} plates placed on PrusaSlicer beds 1-{s.beds_used}")
            if s.extruder_map:
                lines.append("  Extruders remapped: " + ", ".join(
                    f"{k}→{v}" for k, v in sorted(s.extruder_map.items())
                ))
            if s.settings_written:
                lines.append(f"  Settings: {result.target_description}")
                lines.append(f"  Printer profile: {s.printer_name} ({s.extruders} extruders)")
                lines.append(f"  Print profile:   {s.print_name}")
                for i, name in enumerate(s.filament_names, start=1):
                    lines.append(f"  Extruder {i}: {name}")
                if s.custom_gcodes_written:
                    lines.append(f"  Colour changes/pauses carried over: {s.custom_gcodes_written}")
                if s.layer_ranges_written:
                    lines.append(f"  Layer height ranges carried over: {s.layer_ranges_written}")
                if s.text_volumes:
                    lines.append(f"  Editable text parts: {s.text_volumes}")
            else:
                lines.append(f"  Settings not converted ({result.target_description})")
            for w in s.warnings:
                lines.append(f"  note: {w}")
            message = "\n".join(lines)
        except Exception:
            message = "ERROR:\n" + traceback.format_exc()
        try:
            self.master.after(0, lambda: self._done(message))
        except TclError:
            pass

    def _done(self, message: str) -> None:
        if self.closing:
            self.running = False
            self.master.destroy()
            return
        self._finished(message)

    def _finished(self, message: str) -> None:
        self._log(message)
        self._set_busy(False)

    def _close(self) -> None:
        if self.running:
            self.closing = True
            self.master.withdraw()
        else:
            self.master.destroy()

    def _set_busy(self, busy: bool) -> None:
        self.running = busy
        self.convert_button.config(
            state=DISABLED if busy else NORMAL,
            text="Converting…" if busy else "Convert",
        )


def main() -> None:
    root = Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
