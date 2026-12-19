
import time
import unittest

from ingestion.extraction.llm_client import CircuitBreaker


class TestCircuitBreaker(unittest.TestCase):

    def test_closed_allows_requests(self):
        cb = CircuitBreaker("test", failure_threshold=3)

        self.assertEqual(cb.state, "CLOSED")
        self.assertTrue(cb.allow_request())

    def test_three_failures_open_circuit(self):
        cb = CircuitBreaker("test", failure_threshold=3)

        for _ in range(3):
            cb.record_failure()

        self.assertEqual(cb.state, "OPEN")
        self.assertFalse(cb.allow_request())

    def test_open_transitions_to_half_open(self):
        cb = CircuitBreaker("test", reset_timeout=0.01)

        for _ in range(3):
            cb.record_failure()

        time.sleep(0.02)

        self.assertTrue(cb.allow_request())
        self.assertEqual(cb.state, "HALF-OPEN")

    def test_only_one_half_open_probe_allowed(self):
        cb = CircuitBreaker("test", reset_timeout=0.01)

        for _ in range(3):
            cb.record_failure()

        time.sleep(0.02)

        self.assertTrue(cb.allow_request())
        self.assertFalse(cb.allow_request())

    def test_success_closes_circuit(self):
        cb = CircuitBreaker("test")

        for _ in range(3):
            cb.record_failure()

        cb.record_success()

        self.assertEqual(cb.state, "CLOSED")
        self.assertEqual(cb.failures, 0)
        self.assertFalse(cb.probe_in_progress)

    def test_neutral_releases_half_open_probe(self):
        cb = CircuitBreaker("test", reset_timeout=0.01)

        for _ in range(3):
            cb.record_failure()

        time.sleep(0.02)

        self.assertTrue(cb.allow_request())
        cb.record_neutral()

        self.assertEqual(cb.state, "HALF-OPEN")
        self.assertFalse(cb.probe_in_progress)
        self.assertTrue(cb.allow_request())


if __name__ == "__main__":
    unittest.main()
