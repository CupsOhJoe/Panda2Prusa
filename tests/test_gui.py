"""The Tkinter GUI must run a conversion in every settings mode without crashing.

Builds the real App and drives the same code path the Convert button takes, with the
Tk main loop running as it does in the app. One Tk root serves the whole module (a
second root in the same process does not always find init.tcl on Windows); each case
gets its own window. Skipped where Tk cannot open a display.
"""

import os
import threading
import time

import pytest

tkinter = pytest.importorskip("tkinter", exc_type=ImportError)

from panda2prusa import gui  # noqa: E402
from test_plates import make_project


@pytest.fixture(scope="module")
def tk_root():
    try:
        root = tkinter.Tk()
    except tkinter.TclError as exc:
        pytest.skip(f"Tk has no display: {exc}")
    root.withdraw()
    yield root
    root.destroy()


def _run_until_idle(tk_root, app, seconds=120):
    deadline = time.monotonic() + seconds

    def poll():
        if not app.running or time.monotonic() > deadline:
            tk_root.quit()
        else:
            tk_root.after(50, poll)

    tk_root.after(50, poll)
    tk_root.mainloop()


@pytest.mark.parametrize("mode", ["presets", "bambu", "none"])
def test_gui_converts_in_every_settings_mode(tk_root, tmp_path, mode):
    inp = make_project(tmp_path / "in.3mf", [(1, 1, 1, 100.0, 100.0), (2, 1, 2, 50.0, 60.0)])
    outp = str(tmp_path / "out.3mf")
    ini = tmp_path / "xl.ini"
    ini.write_text(
        "printer_settings_id = Test XL\nbed_shape = 0x0,360x0,360x360,0x360\nmax_print_height = 360\n"
        "nozzle_diameter = 0.4,0.4\nretract_length = 0.8,0.8\ngcode_flavor = marlin2\n",
        encoding="utf-8",
    )
    win = tkinter.Toplevel(tk_root)
    win.withdraw()
    try:
        app = gui.App(win)
        app.settings_var.set(mode)
        app.printer_var.set(f"File: {ini}")
        app.input_var.set(inp)
        app.output_var.set(outp)
        app._start(inp, outp, [1], {1: 1, 2: 2})
        busy = str(app.convert_button["state"])
        app.convert()
        app._start(inp, outp, [1], {1: 1, 2: 2})
        _run_until_idle(tk_root, app)
        log = app.log.get("1.0", "end")
        idle = str(app.convert_button["state"])
    finally:
        win.destroy()
    assert "ERROR" not in log, log
    assert "Done." in log, log
    assert os.path.exists(outp)
    assert log.count("Converting") == 1, log
    assert (busy, idle) == ("disabled", "normal")


def test_loading_another_file_moves_default_output_unless_customized(tk_root, tmp_path):
    first = make_project(tmp_path / "first.3mf", [(1, 1, 1, 100.0, 100.0)])
    second = make_project(tmp_path / "second.3mf", [(1, 1, 1, 100.0, 100.0)])
    third = make_project(tmp_path / "third.3mf", [(1, 1, 1, 100.0, 100.0)])
    custom = str(tmp_path / "custom.3mf")
    win = tkinter.Toplevel(tk_root)
    win.withdraw()
    try:
        app = gui.App(win)
        app.load_input(first)
        assert app.output_var.get() == str(tmp_path / "first_prusa.3mf")
        app.load_input(second)
        assert app.output_var.get() == str(tmp_path / "second_prusa.3mf")
        app.output_var.set(custom)
        app.load_input(third)
        assert app.output_var.get() == custom
    finally:
        win.destroy()


def test_convert_button_converts_a_typed_input(tk_root, tmp_path):
    browsed = make_project(tmp_path / "browsed.3mf", [(1, 1, 1, 100.0, 100.0)])
    typed = make_project(tmp_path / "typed.3mf", [(1, 1, 1, 100.0, 100.0)])
    win = tkinter.Toplevel(tk_root)
    win.withdraw()
    try:
        app = gui.App(win)
        app.settings_var.set("none")
        app.load_input(browsed)
        app.input_var.set(typed)
        app.convert()
        _run_until_idle(tk_root, app)
        log = app.log.get("1.0", "end")
    finally:
        win.destroy()
    assert "Loaded: typed.3mf" in log and "Done." in log, log
    assert os.path.exists(tmp_path / "typed_prusa.3mf")
    assert not os.path.exists(tmp_path / "browsed_prusa.3mf")


def test_printer_dropdown_reverts_when_cancelled_or_declined(tk_root, monkeypatch):
    win = tkinter.Toplevel(tk_root)
    win.withdraw()
    try:
        app = gui.App(win)
        monkeypatch.setattr(gui.filedialog, "askopenfilename", lambda **kw: "")
        app.printer_var.set(gui._BROWSE_LABEL)
        app._printer_selected()
        first = app.printer_var.get()
        monkeypatch.setattr(gui.filedialog, "askopenfilename", lambda **kw: "/x/my.ini")
        app.printer_var.set(gui._BROWSE_LABEL)
        app._printer_selected()
        monkeypatch.setattr(gui.filedialog, "askopenfilename", lambda **kw: "")
        app.printer_var.set(gui._BROWSE_LABEL)
        app._printer_selected()
        second = app.printer_var.get()
        app.prusa_installed = True
        monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **kw: False)
        app.printer_var.set(gui._BAMBU_LABEL)
        app._printer_selected()
        declined = app._printer_spec()
        auto = app.printer_box["values"][0]
    finally:
        win.destroy()
    assert first == auto
    assert second == "File: /x/my.ini"
    assert declined == "/x/my.ini"


def test_convert_while_mapping_raises_the_open_dialog_and_checks_bounds(tk_root, tmp_path, monkeypatch):
    inp = make_project(tmp_path / "in.3mf", [(1, 1, 1, 100.0, 100.0), (2, 1, 2, 50.0, 60.0)])
    warned = []
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda *a, **kw: warned.append(a[1]))
    win = tkinter.Toplevel(tk_root)
    win.withdraw()
    try:
        app = gui.App(win)
        app.load_input(inp)
        app.convert()
        dialog = app.mapping
        app.convert()
        dialogs = [w for w in win.winfo_children() if isinstance(w, tkinter.Toplevel)]
        entries = [w for f in dialog.winfo_children() if isinstance(f, tkinter.Frame)
                   for w in f.winfo_children() if isinstance(w, tkinter.Entry)]
        convert_btn = [w for f in dialog.winfo_children() if isinstance(f, tkinter.Frame)
                       for w in f.winfo_children() if isinstance(w, tkinter.Button) and w.cget("text") == "Convert"][0]
        entries[0].delete(0, "end")
        entries[0].insert(0, "100")
        convert_btn.invoke()
        still_open = app.mapping is dialog
        dialog.destroy()
        after_cancel = (app.mapping, app.running)
        app.convert()
        reopened = app.mapping is not None
        app.mapping.destroy()
    finally:
        win.destroy()
    assert dialog is not None and dialogs == [dialog]
    assert warned and "1 to 99" in warned[0]
    assert still_open
    assert after_cancel == (None, False)
    assert reopened


def test_gui_recovers_when_the_worker_cannot_start(tk_root, tmp_path, monkeypatch):
    inp = make_project(tmp_path / "in.3mf", [(1, 1, 1, 100.0, 100.0)])
    win = tkinter.Toplevel(tk_root)
    win.withdraw()
    try:
        app = gui.App(win)
        app.settings_var.set("none")

        def refuse(self):
            raise RuntimeError("can't start new thread")

        monkeypatch.setattr(gui.threading.Thread, "start", refuse)
        app._start(inp, str(tmp_path / "out.3mf"), [1], None)
        state = str(app.convert_button["state"])
        log = app.log.get("1.0", "end")
    finally:
        win.destroy()
    assert (app.running, state) == (False, "normal")
    assert "can't start new thread" in log


def test_closing_mid_job_finishes_the_write(tk_root, tmp_path, monkeypatch):
    inp = make_project(tmp_path / "in.3mf", [(1, 1, 1, 100.0, 100.0)])
    outp = tmp_path / "out.3mf"
    release = threading.Event()
    real = gui.convert_file

    def gated(*args, **kwargs):
        release.wait(30)
        return real(*args, **kwargs)

    monkeypatch.setattr(gui, "convert_file", gated)
    win = tkinter.Toplevel(tk_root)
    try:
        app = gui.App(win)
        app.settings_var.set("none")
        app._start(inp, str(outp), None, None)
        app._close()
        hidden = win.state() == "withdrawn" and win.winfo_exists()
        release.set()
        _run_until_idle(tk_root, app)
        tk_root.update()
        gone = not win.winfo_exists()
    finally:
        release.set()
        if win.winfo_exists():
            win.destroy()
    assert hidden and gone
    assert outp.exists()


@pytest.mark.parametrize("bad_plate", [",", "0", "1,-2"])
def test_plate_validation_rejects_bad_inputs(tk_root, tmp_path, monkeypatch, bad_plate):
    inp = make_project(tmp_path / "in.3mf", [(1, 1, 1, 100.0, 100.0)])
    warned = []
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda *a, **kw: warned.append(a[0]))
    win = tkinter.Toplevel(tk_root)
    win.withdraw()
    try:
        app = gui.App(win)
        app.load_input(inp)
        app.plate_var.set(bad_plate)
        app.convert()
    finally:
        win.destroy()
    assert warned == ["Bad plate"]
    assert not app.running
