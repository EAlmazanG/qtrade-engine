from unittest import TestCase

from audit_paper import collect


class PaperAuditTest(TestCase):
    def test_returns_a_paged_trace_without_arbitrary_payloads(self) -> None:
        def read(path: str) -> object:
            if path == "state":
                return {"role": "auditor", "mode": "paper", "state": {"status": "ready"}}
            self.assertEqual(path, "journal?reference=fixture-order&after=3&limit=1")
            return {
                "items": [
                    {
                        "id": 4,
                        "reference": "fixture-order",
                        "time": "2026-01-01T10:00:00Z",
                        "kind": "order_filled",
                        "payload": {"omitted": True},
                    }
                ],
                "next_cursor": 4,
            }

        result = collect(read, "fixture-order", 3, 1)
        self.assertEqual(result["next_cursor"], 4)
        self.assertEqual(result["runner_status"], "ready")
        self.assertEqual(
            result["events"],
            [
                {
                    "id": 4,
                    "time": "2026-01-01T10:00:00Z",
                    "kind": "order_filled",
                }
            ],
        )

    def test_refuses_operator_or_non_paper_state(self) -> None:
        for response in (
            {"role": "operator", "mode": "paper"},
            {"role": "auditor", "mode": "live"},
        ):

            def read(path: str, response: dict[str, str] = response) -> object:
                self.assertEqual(path, "state")
                return response

            with self.assertRaisesRegex(ValueError, "paper auditor"):
                collect(read, "fixture-order", 0, 50)
