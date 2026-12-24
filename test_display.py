"""Real Tk layout and input on an isolated X display. Never starts GPIO or exports."""

import os
import time
import unittest
from contextlib import contextmanager
from tempfile import TemporaryDirectory


@contextmanager
def release_tk_windows():
    """A later collection can run on the save thread, where Tcl objects cannot be destroyed."""
    import gc
    import tkinter as tk
    import weakref
    from unittest.mock import patch

    windows = []
    init = tk.Tk.__init__

    def track(window, *args, **kwargs):
        init(window, *args, **kwargs)
        windows.append(weakref.ref(window))

    enabled = gc.isenabled()
    try:
        gc.disable()
        with patch.object(tk.Tk, "__init__", track):
            yield
        retained = sum(ref() is not None for ref in windows)
        if not windows or retained:
            raise AssertionError(f"Retained {retained} of {len(windows)} Tk windows after close")
    finally:
        gc.collect()
        if enabled:
            gc.enable()


@unittest.skipUnless(os.getenv("PIMAT_TEST_DISPLAY") == "1", "use an isolated Xvfb display")
class DisplayTests(unittest.TestCase):
    def setUp(self):
        from practice import Practice
        from timer import Stopwatch

        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.game = Stopwatch(keyboard=True, session=Practice(self.temp.name, live=False))
        self.addCleanup(self.game.exit)
        self.root = self.game.root
        self.root.update()
        self.root.focus_force()
        self.pump()

    def pump(self, duration=0.03):
        end = time.monotonic() + duration
        while time.monotonic() < end:
            self.root.update()
            time.sleep(.002)

    def keys(self, pressed):
        action = "KeyPress" if pressed else "KeyRelease"
        for key in ("f", "j"):
            self.root.event_generate(f"<{action}-{key}>")
        self.pump()

    def test_keyboard_repeat_cancel_and_save(self):
        session = self.game.session
        self.keys(True)
        self.assertEqual(session.timer.state, "armed")
        self.keys(True)
        self.keys(False)
        self.assertEqual(session.timer.state, "running")
        self.root.event_generate("<KeyPress-Escape>")
        self.pump()
        self.assertTrue(session.idle)
        self.assertFalse(session.history.entries)
        start_scramble = session.scramble
        self.keys(True)
        self.keys(False)
        self.pump(.08)
        self.keys(True)
        self.keys(False)
        self.assertTrue(session.idle)
        session.flush()
        self.assertEqual([row.scramble for row in session.history.entries], [start_scramble.strip()])
        self.assertNotEqual(self.game.display.cget("text"), "0.00")
        for page in (self.game.view_settings, self.game.view_records, self.game.view_solves):
            page()
            self.pump()
            self.assertTrue(self.game.backButton.winfo_ismapped())
            self.game.view_timer()
            self.pump()

    def test_gear_menu_returns_to_the_same_3x3_scramble(self):
        game = self.game
        original = game.scramble.cget("text")
        for puzzle in ("4x4x4", "3x3x3"):
            game.view_settings()
            self.pump()
            game.selectedCube.set(puzzle)
            game.view_timer()
            self.pump()
            self.assertEqual(game.session.puzzle, puzzle)
        self.assertEqual(game.scramble.cget("text"), original)

    def test_selected_time_deletes_one_duplicate(self):
        game = self.game
        game.session.history.append(1144, "R U")
        game.session.history.append(1144, "F B")
        game.view_solves()
        self.pump()
        game.solvesList.selection_set(0)
        game.removeSelected.invoke()
        self.assertEqual([row.scramble for row in game.session.history.entries], ["R U"])
        self.assertEqual(game.solvesList.get(0), "  1) 11.44")
