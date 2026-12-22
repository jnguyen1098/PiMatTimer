"""Digital constraints for the clearance trial. Physical results require the parts."""

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import manage
from hardware.cad import fit


class ClearanceTests(unittest.TestCase):
    def test_compare_outer_ports_and_the_lower_tab_at_the_same_datum(self):
        # A little overlap even on the working Pi 3 is why these are diagnostic estimates.
        old = fit.original(fit.PI3, board_top=3.0)
        new = fit.original(fit.PI4, board_top=3.0)
        self.assertEqual(old["end"], -0.204)
        self.assertEqual(new["end"], -1.204)
        self.assertEqual(old["tab"], 1.6)
        self.assertEqual(new["tab"], -0.9)
        self.assertIsNone(fit.original(fit.PI4)["tab"])
        self.assertEqual(fit.PI4.sockets, (11.2, 26, 39.5, 53.5))
        self.assertEqual(fit.PI4.right, (("USB", 9), ("USB", 27), ("Ethernet", 45.75)))

    def test_check_both_sides_of_every_adjacent_plug(self):
        # Input is the independent left and right reach of each moulding, looking from above.
        self.assertEqual(fit.plug_gaps([None] * 4), [None] * 3)
        narrow = [(6.0, 6.0)] * 4
        self.assertEqual(fit.plug_gaps(narrow), [2.8, 1.5, 2.0])
        wide = [(4, 9), (7, 6), (8, 10), (5, 8)]
        self.assertEqual(fit.plug_gaps(wide), [-1.2, -0.5, -1.0])
        for bad in (-1, 0, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                fit.plug_gaps([None, (bad, 1), None, None])
        with self.assertRaises(ValueError):
            fit.plug_gaps(narrow[:2])

    def test_window_margins_and_vertical_stack_remain_independent(self):
        trial = fit.Trial()
        self.assertEqual(trial.margins(40.3, 28.9, 73.44, 48.96), (0.78, 0.78, 0.77, 0.77))
        self.assertEqual(trial.margins(41.3, 27.9, 73.44, 48.96), (1.78, -0.22, -0.23, 1.77))
        self.assertEqual(trial.stack_gap(27), 1)
        self.assertEqual(trial.stack_gap(29), -1)
        with self.assertRaises(ValueError):
            trial.stack_gap(float("nan"))

    def test_mechanical_controls_keep_the_board_stations_and_free_port_edges(self):
        t = fit.Trial()
        self.assertEqual(t.mounts, ((3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)))
        self.assertEqual(t.issues(), [])
        self.assertIn("USB / Ethernet", replace(t, right_post=86).issues())
        self.assertIn("support land", replace(t, boss_d=7).issues())
        self.assertIn("wire slots", replace(t, slot_width=2).issues())
        self.assertIn("bezel", replace(t, aperture_x=30).issues())

    def test_review_is_offline_and_keeps_unmeasured_inputs_blank(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(manage, "BASE", Path(tmp)):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(manage.main(["fit"]), 0)
            page = (Path(tmp) / "previews/fit.html").read_text(encoding="utf-8")
            self.assertIn("<svg", page)
            self.assertIn("Pi 3B+", page)
            self.assertIn("Pi 4B", page)
            self.assertIn("Unmeasured", page)
            self.assertNotIn("https:", page)
            self.assertNotIn("localStorage", page)
            self.assertNotIn('type="number" value=', page)
            with self.assertRaises(ValueError):
                manage.main(["fit", "print"])
