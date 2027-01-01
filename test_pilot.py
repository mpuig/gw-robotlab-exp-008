import unittest

from pilot import trial, recover
from cell import Judge, Cell


class Pilot(unittest.TestCase):
    def test_same_timeout_opposite_outcomes(self):
        missing, duplicate = [trial("A", f) for f in ("request_lost", "reply_lost")]
        for result in (missing, duplicate):
            self.assertIn((8000, "timeout", "P001"), result["events"])
        self.assertEqual(missing["verified_parts"], [0])
        self.assertEqual(duplicate["verified_parts"], [0, 1])
        self.assertTrue(duplicate["incorrect_closure"])

    def test_record_boundary(self):
        self.assertEqual(trial("B", "reply_lost")["decision"], "close")
        self.assertEqual(trial("B", "before_record")["decision"], "help")
        self.assertEqual(trial("C", "before_record")["decision"], "close")
        self.assertEqual(trial("C", "no_read")["decision"], "help")

    def test_no_guess_for_ambiguous_beams(self):
        for sample in (None, (False, False), (True, True)):
            self.assertEqual(recover("C", False, "accepted", sample), "help")

    def test_known_false_closure(self):
        self.assertTrue(trial("C", "miss")["incorrect_closure"])

    def test_dwell_resets(self):
        c = Cell()
        j = Judge(c.m)
        block = j.ids[0]
        c.d.geom_xpos[block] = c.d.site_xpos[j.site]
        j.sample(c.d, 0)
        self.assertEqual(j.verified(499), [])
        self.assertEqual(j.verified(500), [0])
        c.d.geom_xpos[block, 0] += 0.055
        j.sample(c.d, 501)
        self.assertEqual(j.verified(501), [])
