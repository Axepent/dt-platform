import unittest

from verifier import Checker, T_MAX_MS, WINDOW
from secure import sign


class VerifierTests(unittest.TestCase):
    def setUp(self):
        self.key = b"A" * 32  # Тестовий ключ лише для перевірок у пам'яті.
        self.topic = "lab-test/device-01/telemetry"
        self.now = 1_800_000_000_000
        self.checker = Checker(self.key)

    def message(self, seq=100, ts=None):
        return sign(self.key, self.topic, {
            "seq": seq,
            "ts": self.now if ts is None else ts,
            "sh": 12.5,
        })

    def test_valid_message(self):
        self.assertIsNone(
            self.checker.check(self.topic, self.message(), self.now)
        )

    def test_invalid_tag(self):
        msg = {"seq": 100, "ts": self.now, "sh": 12.5, "mac": "invalid"}
        self.assertEqual(self.checker.check(self.topic, msg, self.now), "тег")
        self.assertIsNone(
            self.checker.check(self.topic, self.message(), self.now)
        )

    def test_duplicate(self):
        msg = self.message()
        self.assertIsNone(self.checker.check(self.topic, msg, self.now))
        self.assertEqual(self.checker.check(self.topic, msg, self.now), "дублікат")

    def test_sequence_window(self):
        self.assertIsNone(
            self.checker.check(self.topic, self.message(seq=100), self.now)
        )
        self.assertIsNone(
            self.checker.check(
                self.topic, self.message(seq=100 - WINDOW + 1), self.now
            )
        )
        self.assertEqual(
            self.checker.check(
                self.topic, self.message(seq=100 - WINDOW), self.now
            ),
            "застарілий номер",
        )

    def test_timestamp_window(self):
        for offset in (-T_MAX_MS - 1, T_MAX_MS + 1):
            with self.subTest(offset=offset):
                msg = self.message(ts=self.now + offset)
                self.assertEqual(
                    self.checker.check(self.topic, msg, self.now), "час"
                )

        boundary = self.message(ts=self.now - T_MAX_MS)
        self.assertIsNone(self.checker.check(self.topic, boundary, self.now))