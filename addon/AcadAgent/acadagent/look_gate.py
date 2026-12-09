"""look_gate - the look check after design level 1 (R1408, SPEC-style i).

When design level 1 ends on a clean build, the panel shows a card instead
of sending level 2 at once: a picture of the model, the style, a countdown
and four buttons (Go on, Change the style, Tell it what to change, Wait for
me). Level 2 goes out only after the person says so or the countdown ends.

Hook (panel._reply, the clean-level branch): the level-1 checkpoint is
saved first, then ``look_gate.show(panel, panel._cur)`` when
``enabled(panel)``. show() never advances the ladder itself; only Go on or
the end of the countdown call ``panel._advance_level(1)``.

The card is bound to the ChatState it was shown for. Before every tick and
every button it checks, in this order:

    the card widget still exists         else nothing happens
    the chat's document is open          else SUPERSEDED "closed"
    the ladder marker still says level 1 else SUPERSEDED "superseded"
                                         (the person sent their own
                                         message, or pressed Stop)
    panel._cur is that ChatState         else the countdown holds
    nothing is running (no turn, no
    rebuild)                             else the countdown holds

So a countdown can never send level 2 into another chat, and it does
nothing during the person's own turn.

The card keeps itself in the chat transcript (``to_entry``) through the
panel's entry registry (``panel.register_entry_kind("lookgate", ...)``).
An unanswered card comes back PAUSED, with live buttons and no countdown.

The style sheet is STYLE-4's (``style_ui.open_sheet``, ``classify_change``,
``apply_style_colours``; INT-C3). It is imported when a button needs it; a
missing style_ui only hides that path.

Settings (INT-C7): ``look_gate`` (bool, default True) and
``look_gate_seconds`` (int, default 90, clamped 15-600). ``settings_row``
draws both for the Settings dialog (STYLE-4 mounts it in settings.agent).
Environment: ATECH_LOOK_GATE=0 turns the gate off; on Qt's offscreen
platform it is off unless ATECH_LOOK_GATE=1 (INT-C8).
"""
import importlib
import os

from PySide6 import QtCore, QtGui, QtWidgets

from . import build, settings, style

KIND = "lookgate"
ENV = "ATECH_LOOK_GATE"
LEVEL = 1
#: the countdown's tick in ms (tests patch it)
TICK_MS = 1000
SECONDS_DEFAULT = 90
SECONDS_MIN, SECONDS_MAX = 15, 600
#: after this many redos the card offers "Go on" only
MAX_REDO = 3
PICTURE_W, PICTURE_H = 960, 720
#: the picture's width in the card, in px
THUMB_W = 300

CHOICES = ("", "go", "timeout", "palette", "form", "words", "redo-limit",
           "superseded", "closed")

# ---- user-facing text (each line at most 12 words, no dashes)
# Final review (style-words-unexplained): the card names the feature
# (Settings calls it "Look check"), says what level 1 is and what goes on.
TITLE = "Look check: the rough shape is ready. Does the look feel right?"
AGENT_CHOICE = "Agent's choice"
STYLE_LINE = "Style: %s"
COUNTDOWN = "Going on to the next step in %d s"
PAUSED = "Paused. Pick one when you are ready."
NO_PICTURE = "Look at the model in the 3D view."
HOLD_OTHER = "Paused while you are in another chat"
HOLD_BUSY = "Paused while the app is busy"
HOLD_SHEET = "Paused while you pick a style"
HOLD_TYPING = "Paused while you type"
REDO_LIMIT = "You changed it three times. Go on from here."
NO_SHEET = "The style sheet is not available here."
SAVE_FAILED = "The style could not be saved."
NOT_CHANGED = "The style was not changed. Try again in a moment."
WORDS_HINT = "What should change? For example: rounder corners"
BTN_GO = "Go on"
#: R1777: while the countdown runs the button itself says so. The line
#: above the buttons is small and grey, and a card that goes on by itself
#: without that being seen reads as a fault (Julius, 2026-12-09).
BTN_GO_IN = "Go on (%d s)"
BTN_STYLE = "Change the style"
BTN_TELL = "Tell it what to change"
BTN_WAIT = "Wait for me"
BTN_SEND = "Send"
#: the line an answered card shows, by choice
DONE_LINES = {
    # R1757: no "level 2" - the person sees steps with names
    "go": "Going on to the next step.",
    "timeout": "Nobody answered in time, so it went on with this look.",
    "palette": "New colours. Going on.",
    "form": "Redoing the shape in the new style.",
    "words": "Redoing the shape with your changes.",
    "redo-limit": "Going on to the next step.",
    "superseded": "You took over, so the design steps stopped.",
    "closed": "The document was closed, so the design steps stopped.",
}
REOPENED = ("This chat was reopened, so the design steps stopped. "
            "Send a message to go on.")

#: the note before a redo turn's text (panel._send_level(note=...))
REDO_NOTE = "Redo level 1"
REDO_WORDS = (
    "The user looked at the level 1 build and asks for these changes:\n"
    "%s\n"
    "Redo level 1 with them. Keep the Atech board, the modules, the openings "
    "and the size unless the user asked to change them.")
REDO_FORM = (
    "The user changed the style at the look check: %s to %s. style.json now "
    "holds the new style. Redo level 1 in it. Keep the board, the modules, the "
    "cables, every opening, the fasteners, the split and the size. Change the "
    "edges, the surfaces, the details and the colours to the new style "
    "direction.")


def _log(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintLog("[AcadAgent look_gate] %s\n" % msg)
    except Exception:                                  # noqa: BLE001
        pass


def _alive(obj):
    if obj is None:
        return False
    try:
        import shiboken6
        return shiboken6.isValid(obj)
    except Exception:                                  # noqa: BLE001
        return True


def _atech_style():
    build._kit_on_path()
    import atech_style
    return atech_style


def _style_ui():
    """STYLE-4's module (INT-C3), or None when it is not there."""
    try:
        return importlib.import_module(__package__ + ".style_ui")
    except Exception as exc:                           # noqa: BLE001
        _log("style_ui not available: %r" % (exc,))
        return None


def _panel_mod():
    return importlib.import_module(__package__ + ".panel")


# ------------------------------------------------------------ the switches
def enabled(panel=None):
    """True when the gate runs after level 1 (SPEC i.1)."""
    env = os.environ.get(ENV, "")
    if env == "0":
        return False
    try:
        if settings.load().get("look_gate", True) is False:
            return False
    except Exception:                                  # noqa: BLE001
        pass
    try:
        if not build.levels_on():
            return False
    except Exception:                                  # noqa: BLE001
        return False
    if QtWidgets.QApplication.instance() is None:
        return False
    if os.environ.get("QT_QPA_PLATFORM", "").startswith("offscreen") \
            and env != "1":
        return False
    return True


def seconds():
    """The countdown length: settings look_gate_seconds, 15-600, else 90."""
    try:
        n = int(settings.load().get("look_gate_seconds", SECONDS_DEFAULT))
    except (TypeError, ValueError):
        n = SECONDS_DEFAULT
    except Exception:                                  # noqa: BLE001
        n = SECONDS_DEFAULT
    return max(SECONDS_MIN, min(SECONDS_MAX, n))


def _marker_level(ws):
    try:
        st = build._levels().read(ws)
    except Exception as exc:                           # noqa: BLE001
        _log("ladder marker: %r" % (exc,))
        return None
    return st["level"] if st else None


def _redo_count(state):
    try:
        return max(0, int(getattr(state, "look_gate_redo", 0) or 0))
    except (TypeError, ValueError):
        return 0


# ------------------------------------------------------------------ picture
def _place(tmp, dst):
    """Move the file `tmp` to `dst` without ever writing through a link at
    `dst` (R1599). A rename replaces a link; when the two folders are on
    different disks the old entry is removed and a new file is made that
    refuses to open a link."""
    try:
        os.replace(tmp, dst)
        return
    except OSError:
        pass
    try:
        if os.path.islink(dst) or os.path.isfile(dst):
            os.unlink(dst)
        flags = (os.O_WRONLY | os.O_CREAT | os.O_EXCL
                 | getattr(os, "O_NOFOLLOW", 0))
        fd = os.open(dst, flags, 0o644)
        with os.fdopen(fd, "wb") as out, open(tmp, "rb") as src:
            while True:
                chunk = src.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def take_picture(ws, n, view=True):
    """The card's picture: the 3D view captured into <ws>/lookgate_<n>.png;
    if that fails (or `view` is False: the 3D view shows another
    document), <ws>/review.png when it is newer than model.py. Returns
    the file name in `ws`, or "" (no picture)."""
    name = "lookgate_%d.png" % n
    if view:
        try:
            from . import capture
            # R1599: the design script can write the chat folder, so it can
            # leave a link under this name. The picture is captured into the
            # app's own session folder and then put in place, never written
            # through whatever is at <ws>/lookgate_<n>.png.
            tmp = capture.capture(path=None, width=PICTURE_W,
                                  height=PICTURE_H, view_name="Isometric",
                                  fit=True, restore=True)
            _place(tmp, os.path.join(ws, name))
            return name
        except Exception as exc:                       # noqa: BLE001
            _log("picture not captured: %r" % (exc,))
    try:
        review = os.path.join(ws, "review.png")
        script = os.path.join(ws, build.SCRIPT)
        if os.path.isfile(review) and not os.path.islink(review) and (
                not os.path.exists(script)
                or os.path.getmtime(review) > os.path.getmtime(script)):
            return "review.png"
    except OSError:
        pass
    return ""


# --------------------------------------------------------------------- card
class LookGateCard(QtWidgets.QFrame):
    """The look check card, bound to one ChatState (SPEC i.2, i.3)."""

    def __init__(self, panel, state, image="", redo=0, choice="",
                 seconds_left=None, restored=False, parent=None):
        super().__init__(parent)
        self.setObjectName("LookGate")
        self.setProperty("card", "true")
        self.panel = panel
        self.state = state
        self.ws = getattr(state, "ws", None)
        self.level = LEVEL
        self.image = image or ""
        self.redo = int(redo or 0)
        self.choice = choice if choice in CHOICES else ""
        self.total = seconds()
        self.seconds_left = self.total if seconds_left is None \
            else max(0, int(seconds_left))
        self.critic = ""
        self.restored = restored
        self.phase = "showing"          # showing | paused | sheet | typing | done
        self._sheet_answered = False

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)

        self.title = QtWidgets.QLabel(TITLE)
        self.title.setObjectName("LookGateTitle")
        self.title.setProperty("textRole", "title")
        self.title.setWordWrap(True)
        lay.addWidget(self.title)

        self.picture = QtWidgets.QLabel()
        self.picture.setObjectName("LookGatePicture")
        self.picture.setProperty("textRole", "secondary")
        self.picture.setWordWrap(True)
        lay.addWidget(self.picture)
        self._show_picture()

        self.summary = QtWidgets.QLabel(self._summary_text())
        self.summary.setObjectName("LookGateStyle")
        self.summary.setProperty("textRole", "body")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)

        self.status = QtWidgets.QLabel()
        self.status.setObjectName("LookGateStatus")
        self.status.setProperty("textRole", "secondary")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        self.go_btn = style.button(BTN_GO, "primary", "sm", name="LookGateGo",
                                   on_click=lambda: self.on_go())
        self.style_btn = style.button(BTN_STYLE, "secondary", "sm",
                                      name="LookGateStyleBtn",
                                      on_click=lambda: self.on_change_style())
        self.tell_btn = style.button(BTN_TELL, "secondary", "sm",
                                     name="LookGateTell",
                                     on_click=lambda: self.on_tell())
        self.wait_btn = style.button(BTN_WAIT, "quiet", "sm", name="LookGateWait",
                                     on_click=lambda: self.on_wait())
        self.buttons = [self.go_btn, self.style_btn, self.tell_btn, self.wait_btn]
        flow = QtWidgets.QGridLayout()
        flow.setHorizontalSpacing(6)
        flow.setVerticalSpacing(6)
        flow.addWidget(self.go_btn, 0, 0)
        flow.addWidget(self.style_btn, 0, 1)
        flow.addWidget(self.tell_btn, 1, 0)
        flow.addWidget(self.wait_btn, 1, 1)
        row.addLayout(flow)
        row.addStretch(1)
        lay.addLayout(row)

        # "Tell it what to change": inline, never the chat composer (a
        # composer message is a user turn, and a user turn ends the ladder)
        self.words_box = QtWidgets.QWidget()
        self.words_box.setObjectName("LookGateWordsBox")
        self.words_box.setProperty("atech", "true")
        wl = QtWidgets.QHBoxLayout(self.words_box)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(6)
        self.words = QtWidgets.QLineEdit()
        self.words.setObjectName("LookGateWords")
        self.words.setPlaceholderText(WORDS_HINT)
        self.words.returnPressed.connect(lambda: self.on_send_words())
        self.send_btn = style.button(BTN_SEND, "primary", "sm", name="LookGateSend",
                                     on_click=lambda: self.on_send_words())
        wl.addWidget(self.words, 1)
        wl.addWidget(self.send_btn)
        self.words_box.hide()
        lay.addWidget(self.words_box)

        # the countdown dies with the card (a chat switch or New chat
        # deletes the widget)
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self._tick)

        if self.redo >= MAX_REDO:
            # the redo limit: Go on only, the countdown still runs
            for b in (self.style_btn, self.tell_btn, self.wait_btn):
                b.hide()
            limit = QtWidgets.QLabel(REDO_LIMIT)
            limit.setObjectName("LookGateLimit")
            limit.setProperty("textRole", "secondary")
            limit.setWordWrap(True)
            lay.insertWidget(lay.indexOf(self.status), limit)
        if self.choice:
            self._answered(self.choice, DONE_LINES.get(self.choice, ""))
        else:
            self._show_countdown()

    # ---- drawing
    def _summary_text(self):
        try:
            s = _atech_style()
            text = s.summary(s.load(self.ws)) if self.ws else ""
        except Exception as exc:                       # noqa: BLE001
            _log("style summary: %r" % (exc,))
            text = ""
        return STYLE_LINE % (text or AGENT_CHOICE)

    def _show_picture(self):
        path = os.path.join(self.ws, self.image) if self.ws and self.image else ""
        pix = QtGui.QPixmap(path) if path and os.path.isfile(path) else QtGui.QPixmap()
        if pix.isNull():
            self.picture.setPixmap(QtGui.QPixmap())
            self.picture.setText(NO_PICTURE)
            return
        self.picture.setText("")
        self.picture.setPixmap(pix.scaledToWidth(
            THUMB_W, QtCore.Qt.SmoothTransformation))

    def _show_countdown(self):
        self.status.setText(COUNTDOWN % self.seconds_left)
        self.go_btn.setText(BTN_GO_IN % self.seconds_left)

    def _say(self, line):
        # any other line: the countdown is not running (paused, held, done)
        self.status.setText(line)
        self.go_btn.setText(BTN_GO)

    def _answered(self, choice, line):
        self.choice = choice
        self.phase = "done"
        self.timer.stop()
        # R1777: an answered card is a record. Its buttons go; greyed out
        # they read as "why can I not press these?".
        for b in self.buttons + [self.send_btn]:
            b.setEnabled(False)
            b.hide()
        self.words.setEnabled(False)
        self.words_box.hide()
        self._say(line)

    # ---- the countdown
    def start(self):
        if self.phase == "showing" and not self.choice:
            self._show_countdown()
            self.timer.start()

    def pause(self):
        """PAUSED: no countdown, the buttons stay live."""
        if self.choice:
            return
        self.phase = "paused"
        self.timer.stop()
        self.wait_btn.setEnabled(False)
        self._say(PAUSED)

    def _resume(self, restart=False):
        if not _alive(self) or self.choice:
            return
        if restart or self.seconds_left <= 0:
            self.total = seconds()
            self.seconds_left = self.total
        self.phase = "showing"
        self.wait_btn.setEnabled(True)
        self._show_countdown()
        self.timer.start()

    def _check(self, adopt=False):
        """None when the card may act; ("hold", line) when the countdown
        holds; ("end", choice) when the ladder this card was for is gone.
        `adopt` (a button press on the chat on screen): an idle panel whose
        next message would go to another chat is pointed back at this one."""
        p, st = self.panel, self.state
        if st is None or p is None:
            return ("end", "superseded")
        try:
            if p._doc_was_closed(st):
                return ("end", "closed")
        except Exception as exc:                       # noqa: BLE001
            _log("doc check: %r" % (exc,))
        if _marker_level(self.ws) != LEVEL:
            return ("end", "superseded")
        idle = not getattr(p, "_busy", False) and \
            getattr(p, "_pending", None) is None
        if getattr(p, "_cur", None) is not st:
            if adopt and idle and self._on_screen():
                p._cur = st
            else:
                return ("hold", HOLD_OTHER)
        if not idle:
            return ("hold", HOLD_BUSY)
        return None

    def _on_screen(self):
        p = self.panel
        try:
            return p._docs.get(p._shown_key) is self.state
        except Exception:                              # noqa: BLE001
            return False

    def _end(self, choice):
        _reset_redo(self.state)
        line = DONE_LINES.get(choice, "")
        if choice == "superseded" and self.restored:
            line = REOPENED
        _log("look check ended: %s" % choice)
        self._answered(choice, line)

    def _tick(self):
        if not _alive(self) or self.phase != "showing" or self.choice:
            return
        why = self._check()
        if why is not None:
            if why[0] == "end":
                self._end(why[1])
            else:
                self._say(why[1])
            return
        self.seconds_left -= 1
        if self.seconds_left <= 0:
            self.seconds_left = 0
            self._advance("timeout")
            return
        self._show_countdown()

    def _gate_button(self):
        """The checks before a button acts. True when it may act."""
        if not _alive(self) or self.choice:
            return False
        why = self._check(adopt=True)
        if why is None:
            return True
        if why[0] == "end":
            self._end(why[1])
        else:
            self._say(why[1])
        return False

    # ---- the outcomes
    def _advance(self, choice):
        _reset_redo(self.state)
        self._answered(choice, DONE_LINES[choice])
        _log("look check: %s, level 2 goes out" % choice)
        self.panel._advance_level(LEVEL)

    def _redo(self, choice, text):
        """REDO: level 1 again with `text`; the marker stays at 1."""
        levels = build._levels()
        try:
            self.state.look_gate_redo = self.redo + 1
        except Exception:                              # noqa: BLE001
            pass
        self._answered(choice, DONE_LINES[choice])
        _log("look check: %s, level 1 is redone (%d)" % (choice, self.redo + 1))
        self.panel._send_level("%s\n\n%s" % (text, levels.TURN_TAIL),
                               note=REDO_NOTE)

    # ---- the buttons
    def on_go(self):
        if self._gate_button():
            self._advance("go")

    def on_wait(self):
        if self._gate_button():
            self.pause()

    def on_tell(self):
        if not self._gate_button():
            return
        if not self.words_box.isHidden():
            self.words_box.hide()
            self._back(getattr(self, "_typing_was", "showing"))
            return
        self._typing_was = self.phase
        self.phase = "typing"
        self.timer.stop()
        self.words_box.show()
        self.words.setFocus()
        self._say(HOLD_TYPING)

    def on_send_words(self):
        text = self.words.text().strip()
        if not text or not self._gate_button():
            return
        self._redo("words", REDO_WORDS % text[:600])

    def on_change_style(self):
        if not self._gate_button():
            return
        ui = _style_ui()
        if ui is None or not callable(getattr(ui, "open_sheet", None)):
            self._say(NO_SHEET)
            return
        try:
            current = _atech_style().load(self.ws)
        except Exception:                              # noqa: BLE001
            current = None
        was = self.phase
        if was not in ("showing", "paused"):
            was = getattr(self, "_typing_was", "showing") \
                if was == "typing" else "showing"
        self._sheet_was = was
        self.phase = "sheet"
        self.timer.stop()
        self._say(HOLD_SHEET)
        self._sheet_answered = False
        self._sheet_old = current
        try:
            dlg = ui.open_sheet(self.panel, current, self._sheet_done)
        except Exception as exc:                       # noqa: BLE001
            _log("open_sheet: %r" % (exc,))
            dlg = None
        if dlg is None:
            if not self._sheet_answered:
                self._sheet_closed(was)
            return
        try:
            dlg.finished.connect(lambda *_a: self._sheet_closed(was))
        except Exception:                              # noqa: BLE001
            pass

    def _sheet_closed(self, was="showing"):
        """The sheet went away without an answer: back as it was."""
        if not _alive(self) or self._sheet_answered or self.choice:
            return
        self._sheet_answered = True
        self._back(was)

    def _back(self, was):
        """Back to SHOWING or PAUSED, as the card was before the sheet or
        the words box (a "Wait for me" is never undone by them)."""
        self.words_box.hide()
        if was == "paused":
            self.pause()
        else:
            self._resume()

    def _sheet_done(self, new, how=None):
        """on_done(new_style_or_None, how) of style_ui.open_sheet."""
        if not _alive(self) or self._sheet_answered or self.choice:
            return
        self._sheet_answered = True
        ui = _style_ui()
        old = getattr(self, "_sheet_old", None)
        kind = "same"
        if how != "cancel" and ui is not None:
            try:
                kind = ui.classify_change(old, new)
            except Exception as exc:                   # noqa: BLE001
                _log("classify_change: %r" % (exc,))
                kind = how if how in ("palette", "clear", "form") else "same"
        why = self._check()
        if why is not None and why[0] == "end":
            _drop_staging(new)
            self._end(why[1])
            return
        was = getattr(self, "_sheet_was", "showing")
        if kind not in ("palette", "clear", "form"):
            _drop_staging(new)
            self._back(was)
            return
        if why is not None:
            # R1411: a hold (another chat or a turn runs): style.json is not
            # touched while busy and no rebuild starts. The card PAUSES and
            # says so: counting down again would send level 2 in the old
            # style the person just turned down
            _drop_staging(new)
            self.pause()
            self._say(NOT_CHANGED)
            return
        if not self._save_style(new):
            # PAUSED, so the line stays and nothing goes on by itself
            self.pause()
            self._say(SAVE_FAILED)
            return
        if kind == "form":
            self._redo("form", REDO_FORM % (_label(old), _label(new)))
            return
        # palette / clear: free, no agent turn, no message
        try:
            ui.apply_style_colours(self.panel, new, then=None)
        except Exception as exc:                       # noqa: BLE001
            _log("apply_style_colours: %r" % (exc,))
        self.summary.setText(self._summary_text())
        self._resume(restart=True)

    def _save_style(self, new):
        """Write (or clear) style.json, then keep it in the level-1
        checkpoint so a later level's rollback keeps the person's style
        (WAVE1-NOTES STYLE-1 gap)."""
        ui = _style_ui()
        try:
            s = _atech_style()
            if new is None:
                ok = s.clear(self.ws)
            else:
                # R1411: mood pictures picked in the sheet wait in a scratch
                # folder; they go into the chat folder with the style
                bring = getattr(ui, "_bring_files", None)
                if callable(bring):
                    bring(self.ws, new)
                clean = getattr(ui, "_clean", None)
                ok = bool(s.save(self.ws, clean(new) if callable(clean) else new))
        except Exception as exc:                       # noqa: BLE001
            _log("style not saved: %r" % (exc,))
            ok = False
        _drop_staging(new)
        if not ok:
            return False
        try:
            _panel_mod().save_level_checkpoint(self.ws, LEVEL)
        except Exception as exc:                       # noqa: BLE001
            _log("level checkpoint: %r" % (exc,))
        return ok

    # ---- the transcript
    def to_entry(self):
        return {"kind": KIND, "level": self.level, "image": self.image,
                "choice": self.choice, "seconds_left": int(self.seconds_left),
                "critic": self.critic or "", "redo": self.redo}


def _label(d):
    try:
        return _atech_style().summary(d) or AGENT_CHOICE
    except Exception:                                  # noqa: BLE001
        return AGENT_CHOICE


def _drop_staging(d):
    """R1411: the scratch folder of a picked style that will not be used
    (style_ui._drop_staging removes only a folder it made)."""
    ui = _style_ui()
    drop = getattr(ui, "_drop_staging", None)
    if callable(drop) and isinstance(d, dict):
        try:
            drop(d)
        except Exception as exc:                       # noqa: BLE001
            _log("staging: %r" % (exc,))


def _reset_redo(state):
    try:
        if state is not None:
            state.look_gate_redo = 0
    except Exception:                                  # noqa: BLE001
        pass


# --------------------------------------------------------------- the hooks
def _view_shows(panel, state):
    """True when the 3D view is this chat's document (a turn can end while
    the person looks at another document: its picture would be wrong)."""
    try:
        doc = panel._state_doc(state)
        return doc is None or doc is panel._active_document()
    except Exception:                                  # noqa: BLE001
        return True


def show(panel, state):
    """The card for `state` after its clean level 1. Never advances the
    ladder. Returns the card, or None when it could not be drawn (the
    caller then goes on as without a gate)."""
    try:
        redo = _redo_count(state)
        image = take_picture(state.ws, redo + 1, view=_view_shows(panel, state))
        card = LookGateCard(panel, state, image=image, redo=redo)
        panel._add(card)
        card.start()
        _log("look check shown (redo %d)" % redo)
        return card
    except Exception as exc:                           # noqa: BLE001
        _log("look check not shown: %r" % (exc,))
        return None


def from_entry(panel, entry):
    """A kept card drawn again (panel._restore). Answered: buttons off and
    the chosen line. Unanswered: PAUSED, live buttons, no countdown, bound
    to the chat on screen."""
    state = None
    try:
        state = panel._docs.get(panel._shown_key)
    except Exception:                                  # noqa: BLE001
        state = None
    if state is None:
        state = getattr(panel, "_cur", None)
    try:
        redo = int(entry.get("redo") or 0)
    except (TypeError, ValueError):
        redo = 0
    choice = entry.get("choice") or ""
    if choice == "go_on":               # the spelling of STYLE-1's fixture
        choice = "go"
    if choice not in CHOICES:
        choice = "superseded"
    image = entry.get("image") or ""
    if not isinstance(image, str) or os.path.basename(image) != image:
        image = ""
    try:
        left = int(entry.get("seconds_left") or 0)
    except (TypeError, ValueError):
        left = 0
    if state is not None and not choice and redo > _redo_count(state):
        state.look_gate_redo = redo
    card = LookGateCard(panel, state, image=image, redo=redo, choice=choice,
                        seconds_left=left, restored=True)
    crit = entry.get("critic")
    card.critic = crit if isinstance(crit, str) else ""
    if state is None and not choice:
        card._answered("superseded", REOPENED)
    elif not choice:
        card.pause()
    return card


# ------------------------------------------------------------ settings row
SETTING_SWITCH = "Look check: pause when the shape is ready"
SETTING_SECONDS = "Seconds before it goes on"
SETTING_CAPTION = "Changes here apply right away."


def settings_row(container=None):
    """The Settings rows (SPEC i.4), applied at once with settings.update."""
    w = QtWidgets.QWidget()
    w.setObjectName("LookGateSettings")
    w.setProperty("atech", "true")
    lay = QtWidgets.QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(6)
    cfg = {}
    try:
        cfg = settings.load()
    except Exception:                                  # noqa: BLE001
        pass
    sw = QtWidgets.QCheckBox(SETTING_SWITCH)
    sw.setObjectName("LookGateSwitch")
    sw.setChecked(cfg.get("look_gate", True) is not False)
    lay.addWidget(sw)
    row = QtWidgets.QHBoxLayout()
    row.setSpacing(8)
    lab = QtWidgets.QLabel(SETTING_SECONDS)
    lab.setProperty("textRole", "body")
    spin = QtWidgets.QSpinBox()
    spin.setObjectName("LookGateSeconds")
    spin.setRange(SECONDS_MIN, SECONDS_MAX)
    spin.setValue(seconds())
    spin.setEnabled(sw.isChecked())
    lab.setBuddy(spin)
    row.addWidget(lab)
    row.addWidget(spin)
    row.addStretch(1)
    lay.addLayout(row)
    # These two apply at once (settings.update), unlike the engine form
    # above them that Save writes: say so, as the other instant rows do.
    cap = QtWidgets.QLabel(SETTING_CAPTION)
    cap.setObjectName("LookGateCaption")
    cap.setProperty("textRole", "caption")
    lay.addWidget(cap)

    def switched(on):
        spin.setEnabled(bool(on))
        settings.update(look_gate=bool(on))

    sw.toggled.connect(switched)
    spin.valueChanged.connect(lambda v: settings.update(look_gate_seconds=int(v)))
    w.switch, w.seconds = sw, spin
    return w


def _register():
    try:
        _panel_mod().register_entry_kind(KIND, from_entry)
    except Exception as exc:                           # noqa: BLE001
        _log("entry kind not registered: %r" % (exc,))


_register()
