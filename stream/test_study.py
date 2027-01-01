import sqlite3
import unittest
from unittest.mock import AsyncMock

from stream.study import Score
from stream.supervisor import decide, gained_one


class Scoring(unittest.TestCase):
    def test_wrong_order_and_late_claim(self):
        score = Score()
        score.record("A", [], [0])
        score.record("A", [0], [0, 1])
        self.assertFalse(score.close("B", [0, 1]))
        self.assertTrue(score.close("A", [0, 1]))
        self.assertFalse(score.close("A", [0, 1]))

    def test_no_retroactive_credit_or_prior_part(self):
        score = Score()
        self.assertFalse(score.close("B", [0]))
        score.record("B", [0], [0, 1])
        self.assertEqual(score.credits, {})
        self.assertFalse(score.close("A", [0, 1]))
        self.assertFalse(score.close("B", [0]))
        self.assertTrue(score.close("B", [0, 1]))


class Controller(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.addCleanup(self.db.close)
        self.db.execute(
            "CREATE TABLE orders(id TEXT PRIMARY KEY, state TEXT, baseline TEXT)"
        )
        self.db.execute(
            """INSERT INTO orders VALUES ('B', 'pending', '[true,false]')"""
        )

    def test_no_loss(self):
        self.assertFalse(gained_one([1, 0], [0, 1]))
        self.assertFalse(gained_one([0, 0], [1, 1]))
        self.assertFalse(gained_one([1, 0], [1, 0]))
        self.assertTrue(gained_one([1, 0], [1, 1]))

    async def test_recovery_rejects_wrong_ticket_and_wrong_id(self):
        good = dict(id="B", ticket=2, beams=[True, True], done=True)
        call = AsyncMock(side_effect=[2, dict(good, ticket=1), dict(good, id="A")])
        self.assertEqual(await decide(self.db, "durable", "B", call), "help")
        self.assertEqual(
            [a.args[0] for a in call.await_args_list], ["lookup", "status", "status"]
        )

    async def test_pending_without_record_never_resubmits(self):
        call = AsyncMock(return_value=None)
        self.assertEqual(await decide(self.db, "durable", "B", call), "help")
        call.assert_awaited_once_with("lookup", "B")
