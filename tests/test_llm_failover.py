import unittest
from unittest.mock import patch

from ingestion.extraction import llm_client


class TestLLMFailover(unittest.TestCase):

    def setUp(self):
        llm_client._gemini_exhausted = False
        llm_client._groq_disabled = False
        llm_client._groq_api_key = "test-groq-key"
        llm_client._gemini_cooldown_until = 0
        llm_client._groq_cooldown_until = 0

        for circuit in (
            llm_client._gemini_circuit,
            llm_client._groq_circuit,
        ):
            circuit.state = "CLOSED"
            circuit.failures = 0
            circuit.open_until = 0
            circuit.probe_in_progress = False

    @patch.object(llm_client, "_groq_generate")
    @patch.object(llm_client, "generate_content_with_retry")
    def test_gemini_failure_falls_back_to_groq(
        self, mock_gemini, mock_groq
    ):
        mock_gemini.side_effect = llm_client.GeminiDailyQuotaExceeded(
            "Gemini transient failure"
        )
        mock_groq.return_value = '{"result": "success"}'

        result = llm_client.generate_text(
            client=None, prompt="test"
        )

        self.assertEqual(result, '{"result": "success"}')
        mock_groq.assert_called_once()

    @patch.object(llm_client, "_groq_generate")
    @patch.object(llm_client, "generate_content_with_retry")
    def test_gemini_auth_failure_disables_gemini(
        self, mock_gemini, mock_groq
    ):
        mock_gemini.side_effect = llm_client.errors.APIError(
            401, {"error": "unauthorized"}
        )
        mock_groq.return_value = '{"result": "success"}'

        result = llm_client.generate_text(
            client=None, prompt="test"
        )

        self.assertEqual(result, '{"result": "success"}')
        self.assertTrue(llm_client._gemini_exhausted)
        mock_groq.assert_called_once()

    @patch.object(llm_client, "_groq_generate")
    @patch.object(llm_client, "generate_content_with_retry")
    def test_groq_auth_failure_disables_groq(
        self, mock_gemini, mock_groq
    ):
        mock_gemini.side_effect = llm_client.GeminiDailyQuotaExceeded(
            "Gemini daily quota exceeded"
        )
        mock_groq.side_effect = llm_client.requests.HTTPError(
            response=type(
                "Response",
                (),
                {"status_code": 401}
            )()
        )

        with self.assertRaises(
            llm_client.GeminiDailyQuotaExceeded
        ):
            llm_client.generate_text(
                client=None, prompt="test"
            )

        self.assertTrue(llm_client._groq_disabled)

    def test_both_providers_disabled_fail_fast(self):
        llm_client._gemini_exhausted = True
        llm_client._groq_disabled = True

        with self.assertRaises(
            llm_client.GeminiDailyQuotaExceeded
        ):
            llm_client.generate_text(
                client=None, prompt="test"
            )


if __name__ == "__main__":
    unittest.main()
