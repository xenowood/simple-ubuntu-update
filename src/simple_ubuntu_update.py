#!/usr/bin/env python3
"""GTK 4 interface of Simple Ubuntu Update."""

import getpass
import sys
import threading

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

import simple_ubuntu_update_core as core  # noqa: E402

CSS = """
.action-card { padding: 14px 18px; border-radius: 12px; }
.action-card.primary { background: #b8430f; color: #ffffff; }
.action-card.primary:hover { background: #a33a0b; }
.action-card:disabled { opacity: 0.55; }
.card-title { font-size: 17px; font-weight: bold; }
.step { padding: 8px 10px; border-radius: 8px; border: 1px solid alpha(currentColor, 0.18); }
.step.active { background: alpha(#e9a23b, 0.22); border-color: #dca45c; }
.step.done { background: alpha(#4e9a2e, 0.20); border-color: #6fa85a; }
.step.failed { background: alpha(#c01c28, 0.20); border-color: #c01c28; }
.console { border-radius: 12px; background: #1f1b24; }
.console textview, .console textview text { background: #1f1b24; color: #e8e3ee; }
.console textview { font-family: "Ubuntu Sans Mono", "Ubuntu Mono", monospace; font-size: 13px; }
.packages { font-family: "Ubuntu Sans Mono", "Ubuntu Mono", monospace; }
"""

STATE_TEXT = {
    "idle": "Not started", "running": "Running…", "waiting": "Waiting for you",
    "done": "Done", "skipped": "Skipped", "nothing": "Nothing to do", "failed": "Failed",
}


def margins(widget, size):
    for side in ("top", "bottom", "start", "end"):
        getattr(widget, f"set_margin_{side}")(size)


def label(text, *classes, **properties):
    widget = Gtk.Label(label=text, **properties)
    for name in classes:
        widget.add_css_class(name)
    return widget


class Dialog(Gtk.Window):
    """Small modal window with a heading, some content and buttons. Escape cancels."""

    def __init__(self, parent, title, on_result, ok_label, cancel_label="Cancel"):
        super().__init__(transient_for=parent, modal=True, title=title, resizable=False)
        self.set_default_size(440, -1)
        self._on_result = on_result
        self._answered = False

        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        margins(self.box, 20)
        self.set_child(self.box)
        self.box.append(label(title, "title-3", xalign=0))

        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.box.append(self.content)

        row = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        cancel = Gtk.Button(label=cancel_label)
        cancel.connect("clicked", lambda *_: self.answer(False))
        self.ok = Gtk.Button(label=ok_label)
        self.ok.add_css_class("suggested-action")
        self.ok.connect("clicked", lambda *_: self.answer(True))
        row.append(cancel)
        row.append(self.ok)
        self.box.append(row)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)
        self.connect("close-request", self._on_close)

    def _on_key(self, _controller, keyval, _keycode, _state):
        if keyval == Gdk.KEY_Escape:
            self.answer(False)
            return True
        return False

    def _on_close(self, *_):
        self.answer(False, close=False)
        return False

    def answer(self, value, close=True):
        if self._answered:
            return
        self._answered = True
        self._on_result(value)
        if close:
            self.destroy()


class AboutWindow(Gtk.Window):
    """About dialog with two tabs: About and License."""

    def __init__(self, parent):
        super().__init__(transient_for=parent, modal=True, title=f"About {core.APP_NAME}")
        self.set_default_size(470, 540)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        margins(root, 14)
        self.set_child(root)

        stack = Gtk.Stack(vexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE)
        root.append(Gtk.StackSwitcher(stack=stack, halign=Gtk.Align.CENTER))
        root.append(stack)
        stack.add_titled(self._about_page(), "about", "About")
        stack.add_titled(self._license_page(), "license", "License")

        close = Gtk.Button(label="Close", halign=Gtk.Align.END)
        close.connect("clicked", lambda *_: self.close())
        root.append(close)

    def _about_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER)
        icon = Gtk.Image.new_from_icon_name(core.ICON_NAME)
        icon.set_pixel_size(96)
        name = label(core.APP_NAME, "title-2")

        def paragraph(text, *classes):
            return label(text, *classes, wrap=True, max_width_chars=44,
                         justify=Gtk.Justification.CENTER)

        link = Gtk.LinkButton.new_with_label(core.REPO_URL, core.REPO_URL.replace("https://", ""))
        for widget in (icon, name, label(f"Version {core.__version__}"), paragraph(core.COMMENTS),
                       link, paragraph(core.CLAUDE_NOTE), label(core.COPYRIGHT),
                       paragraph("Released under the MIT License.\n"
                                 "This program comes with absolutely no warranty.", "dim-label")):
            box.append(widget)
        return box

    def _license_page(self):
        text = label(core.LICENSE_TEXT, wrap=True, selectable=True, xalign=0, yalign=0)
        margins(text, 6)
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_child(text)
        return scroll


class MainWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=core.APP_NAME)
        self.set_default_size(860, 660)
        self.set_icon_name(core.ICON_NAME)
        self.running = False
        self.workflow = None

        provider = Gtk.CssProvider()
        provider.load_from_string(CSS) if hasattr(provider, "load_from_string") \
            else provider.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_display(
            self.get_display(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self._build_ui()
        self.connect("close-request", self._on_close_request)

    # ------------------------------------------------------------ UI

    def _build_ui(self):
        header = Gtk.HeaderBar()
        about = Gtk.Button(label="About")
        about.connect("clicked", lambda *_: AboutWindow(self).present())
        header.pack_start(about)
        self.set_titlebar(header)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        margins(root, 18)
        self.set_child(root)

        actions = Gtk.Box(spacing=12, homogeneous=True)
        self.auto_button = self._card("Update everything",
                                      "One click: update, upgrade, phased, autoremove, snaps", True)
        self.step_button = self._card("Check for updates",
                                      "Step by step: asks before installing", False)
        self.auto_button.connect("clicked", lambda *_: self._ask_password(True))
        self.step_button.connect("clicked", lambda *_: self._ask_password(False))
        actions.append(self.auto_button)
        actions.append(self.step_button)
        root.append(actions)

        steps = Gtk.Box(spacing=8, homogeneous=True)
        self.step_widgets = []
        for number, name in enumerate(core.STEPS, 1):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            box.add_css_class("step")
            box.append(label(f"{number}. {name}", "heading", xalign=0))
            state = label(STATE_TEXT["idle"], "caption", xalign=0)
            box.append(state)
            steps.append(box)
            self.step_widgets.append((box, state))
        root.append(steps)

        self.view = Gtk.TextView(editable=False, cursor_visible=False, monospace=True,
                                 wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                 left_margin=14, right_margin=14, top_margin=10, bottom_margin=10)
        self.buffer = self.view.get_buffer()
        self.tags = {
            "out": self.buffer.create_tag("out"),
            "cmd": self.buffer.create_tag("cmd", foreground="#8ee06a", weight=Pango.Weight.BOLD),
            "answer": self.buffer.create_tag("answer", foreground="#ffb482", weight=Pango.Weight.BOLD),
            "note": self.buffer.create_tag("note", foreground="#ffd166"),
            "error": self.buffer.create_tag("error", foreground="#ff8a80", weight=Pango.Weight.BOLD),
        }
        self.end_mark = self.buffer.create_mark("end", self.buffer.get_end_iter(), False)
        scroll = Gtk.ScrolledWindow(vexpand=True, overflow=Gtk.Overflow.HIDDEN)
        scroll.add_css_class("console")
        scroll.set_child(self.view)
        root.append(scroll)

        bottom = Gtk.Box(spacing=8)
        self.spinner = Gtk.Spinner()
        self.status = label("Idle", xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        copy = Gtk.Button(label="Copy console")
        copy.connect("clicked", self._copy_console)
        bottom.append(self.spinner)
        bottom.append(self.status)
        bottom.append(copy)
        root.append(bottom)

        self._log("Ready. Choose an action above.", "note")

    def _card(self, title, subtitle, primary):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.append(label(title, "card-title", xalign=0))
        box.append(label(subtitle, xalign=0, wrap=True))
        button = Gtk.Button()
        button.set_child(box)
        button.add_css_class("action-card")
        if primary:
            button.add_css_class("primary")
        return button

    def _copy_console(self, *_):
        start, end = self.buffer.get_bounds()
        self.get_clipboard().set(self.buffer.get_text(start, end, False))

    def _log(self, text, kind="out"):
        self.buffer.insert_with_tags(self.buffer.get_end_iter(), text + "\n", self.tags[kind])
        self.view.scroll_mark_onscreen(self.end_mark)

    def _set_step(self, index, state):
        box, text = self.step_widgets[index]
        for name in ("active", "done", "failed"):
            box.remove_css_class(name)
        style = {"running": "active", "waiting": "active", "done": "done", "failed": "failed"}
        if state in style:
            box.add_css_class(style[state])
        text.set_label(STATE_TEXT[state])
        if state == "waiting":
            self.status.set_label("Waiting for your answer…")
            self.spinner.stop()
        elif state == "running":
            self.status.set_label(f"Running: {core.STEPS[index].lower()}…")
            self.spinner.start()

    def _set_running(self, running):
        self.running = running
        self.auto_button.set_sensitive(not running)
        self.step_button.set_sensitive(not running)
        self.spinner.start() if running else self.spinner.stop()

    # ------------------------------------------------------------ password

    def _ask_password(self, automatic, error=""):
        if self.running:
            return
        workflow = core.Workflow(self._log_from_thread, self._step_from_thread, self._ask_from_thread)
        try:
            needed = workflow.password_needed()
        except OSError as problem:
            self._log(f"Cannot run sudo: {problem}", "error")
            return
        if not needed:
            workflow.needs_password = False
            self._start(workflow, automatic)
            return

        entry = Gtk.PasswordEntry(show_peek_icon=True)

        def result(accepted):
            if accepted:
                workflow.password = entry.get_text()
                self._start(workflow, automatic)
            entry.set_text("")

        dialog = Dialog(self, "Authentication required", result, "Authenticate")
        dialog.content.append(label("Enter your password to run these commands with sudo. "
                                    "It is not saved.", xalign=0, wrap=True, max_width_chars=44))
        dialog.content.append(label(f"Password for {getpass.getuser()}", "heading", xalign=0))
        dialog.content.append(entry)
        if error:
            dialog.content.append(label(error, "error", xalign=0, wrap=True, max_width_chars=44))
        entry.connect("activate", lambda *_: dialog.answer(True))
        dialog.present()
        entry.grab_focus()

    # ------------------------------------------------------------ worker thread

    def _start(self, workflow, automatic):
        self.workflow = workflow
        self._set_running(True)
        self.buffer.set_text("")
        for index in range(len(core.STEPS)):
            self._set_step(index, "idle")
        self.status.set_label("Checking password…")
        threading.Thread(target=self._work, args=(workflow, automatic), daemon=True).start()

    def _work(self, workflow, automatic):
        try:
            workflow.check_password()
        except core.AuthError as error:
            GLib.idle_add(self._auth_failed, automatic, str(error))
            return
        except OSError as error:
            GLib.idle_add(self._finished, f"Cannot run sudo: {error}")
            return
        try:
            summary = workflow.execute(automatic)
        except Exception as error:  # show it instead of leaving the window stuck
            self._log_from_thread(f"{type(error).__name__}: {error}", "error")
            summary = "Stopped because of an error. See the console."
        finally:
            workflow.password = ""
        GLib.idle_add(self._finished, summary)

    def _auth_failed(self, automatic, message):
        self._set_running(False)
        self.status.set_label("Idle")
        self._log(message, "error")
        self._ask_password(automatic, "That did not work. Check the password and try again.")
        return False

    def _finished(self, summary):
        self._set_running(False)
        self.status.set_label(summary)
        self._log(summary, "note")
        return False

    def _log_from_thread(self, text, kind="out"):
        GLib.idle_add(lambda: self._log(text, kind) and False)

    def _step_from_thread(self, index, state):
        GLib.idle_add(lambda: self._set_step(index, state) and False)

    def _ask_from_thread(self, kind, packages):
        done = threading.Event()
        reply = []

        def result(accepted):
            reply.append(accepted)
            done.set()

        GLib.idle_add(self._show_question, kind, packages, result)
        done.wait()
        return reply[0]

    def _show_question(self, kind, packages, result):
        count = len(packages)
        noun = "package" if count == 1 else "packages"
        if kind == "upgrade":
            title, ok, cancel = "Upgrades are available", "Upgrade", "Not now"
            text = f"{count} {noun} can be upgraded. Run sudo apt upgrade now?"
        elif kind == "snaps":
            title, ok, cancel = "Snap updates are available", "Refresh", "Not now"
            noun = "snap" if count == 1 else "snaps"
            text = f"apt is up to date, but {count} {noun} can be updated. Run sudo snap refresh now?"
        else:
            title, ok, cancel = "Install held back packages?", "Install", "Skip"
            text = (f"apt upgrade left {count} {noun} behind, for example because Ubuntu is still "
                    "rolling them out in phases. Install now with apt install?")
        dialog = Dialog(self, title, result, ok, cancel)
        dialog.content.append(label(text, xalign=0, wrap=True, max_width_chars=44))
        listing = label("\n".join(packages), "packages", xalign=0, yalign=0)
        margins(listing, 8)
        scroll = Gtk.ScrolledWindow(propagate_natural_height=True, max_content_height=220,
                                    propagate_natural_width=True)
        scroll.add_css_class("frame")
        scroll.set_child(listing)
        dialog.content.append(scroll)
        dialog.present()
        dialog.ok.grab_focus()
        return False

    # ------------------------------------------------------------ closing

    def _on_close_request(self, *_):
        if self.workflow is not None and self.running and self.workflow.busy:
            self._log("Please wait: closing now could leave packages half installed.", "note")
            return True
        return False


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=core.APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        window = self.get_active_window() or MainWindow(self)
        window.present()


def main():
    GLib.set_prgname(core.APP_ID)
    return App().run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
