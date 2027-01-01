import unittest
from process_pilot import reconcile, trial


class Recovery(unittest.TestCase):
    def test_transaction_boundary(self):
        for fault, expected in [
            ("uncommitted", "accepted"),
            ("committed", "motion_done"),
        ]:
            result = trial("D", fault)
            self.assertIn(
                [8000, "restart_and_duplicate_check", expected], result["events"]
            )
            self.assertEqual(result["new"], [0])
            self.assertEqual(sum(e[1] == "dispatch" for e in result["events"]), 1)

    def test_prior_part_not_credited(self):
        for rule in "CD":
            result = trial(rule, "prior_miss")
            self.assertEqual(result["prior"], [0])
            self.assertEqual(result["new"], [])
            self.assertEqual(result["incorrect_closure"], rule == "C")

    def test_reading_contract(self):
        for sample in [None, (7999, (True, False)), (8000, (True, True))]:
            self.assertEqual(reconcile((False, False), sample, 8000), "help")
        self.assertEqual(reconcile((True, False), (8000, (False, True)), 8000), "help")
        self.assertEqual(reconcile((True, False), (8000, (True, True)), 8000), "close")

    def test_known_failure(self):
        self.assertTrue(trial("D", "false_positive")["incorrect_closure"])
        self.assertEqual(trial("D", "miss")["decision"], "help")
