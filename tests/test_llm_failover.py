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
    def test_gemini_per_minute_rate_limit_falls_back_to_groq(
        self, mock_gemini, mock_groq
    ):
        mock_gemini.side_effect = llm_client.errors.APIError(
            429,
            {
                "error": (
                    "Generate content input tokens per minute "
                    "limit exceeded. Please retry in 57s."
                )
            }
        )
        mock_groq.return_value = '{"result": "groq success"}'

        result = llm_client.generate_text(
            client=None, prompt="test"
        )

        self.assertEqual(result, '{"result": "groq success"}')
        mock_groq.assert_called_once()

        # A per-minute limit must not permanently exhaust Gemini.
        self.assertFalse(llm_client._gemini_exhausted)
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

    @patch.object(llm_client, "generate_text")
    def test_failover_wrapper_returns_text_response(self, mock_generate):
        mock_generate.return_value = '{"result": "success"}'

        response = llm_client.generate_content_with_failover(
            client=None,
            prompt="test",
        )

        self.assertEqual(response.text, '{"result": "success"}')
        mock_generate.assert_called_once()

    @patch.object(llm_client.requests, "post")
    def test_groq_uses_json_mode_when_requested(self, mock_post):
        response = mock_post.return_value
        response.status_code = 200
        response.json.return_value = {
            "choices": [
                {"message": {"content": '{"result": "success"}'}}
            ]
        }

        llm_client._groq_generate(
            "test",
            config={"response_mime_type": "application/json"},
        )

        payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(
            payload["response_format"],
            {"type": "json_object"},
        )

    @patch.object(llm_client.requests, "post")
    def test_groq_uses_text_mode_without_json_config(self, mock_post):
        response = mock_post.return_value
        response.status_code = 200
        response.json.return_value = {
            "choices": [
                {"message": {"content": "Research report"}}
            ]
        }

        llm_client._groq_generate("test", config=None)

        payload = mock_post.call_args.kwargs["json"]
        self.assertNotIn("response_format", payload)

    @patch.object(llm_client, "_groq_generate")
    @patch.object(llm_client, "generate_content_with_retry")
    def test_gemini_503_falls_back_to_groq_with_compacted_prompt(
        self, mock_gemini, mock_groq
    ):
        """When Gemini fails with 503, Groq receives a provider-compacted prompt."""
        from agents.prompt_budget import build_synthesis_prompt

        mock_gemini.side_effect = llm_client.GeminiDailyQuotaExceeded(
            "Gemini HTTP 503 - quota exhausted"
        )
        mock_groq.return_value = '{"result": "groq success"}'

        def fake_builder(**kwargs):
            self.assertEqual(kwargs.get("provider"), "groq")
            return "compacted groq prompt"

        result = llm_client.generate_text(
            client=None,
            prompt="original large prompt",
            prompt_builder=fake_builder,
            prompt_kwargs={
                "original_query": "test query",
                "initial_results": {},
                "followup_results": {},
                "research_mode": "hybrid",
            },
        )

        self.assertEqual(result, '{"result": "groq success"}')
        # Groq must be called with the compacted prompt, not the original.
        mock_groq.assert_called_once_with("compacted groq prompt", None)

    @patch.object(llm_client, "_groq_generate")
    @patch.object(llm_client, "generate_content_with_retry")
    def test_groq_413_not_retried(self, mock_gemini, mock_groq):
        """HTTP 413 from Groq must not trigger repeated retries."""
        from google.genai import errors as genai_errors

        mock_gemini.side_effect = genai_errors.ServerError(503, {}, None)
        mock_groq.side_effect = llm_client.GroqRequestTooLargeError(
            "Groq HTTP 413 Payload Too Large"
        )

        with self.assertRaises(llm_client.GroqRequestTooLargeError):
            llm_client.generate_text(
                client=None,
                prompt="large prompt",
                prompt_builder=lambda **kw: "compacted prompt",
                prompt_kwargs={"query": "test"},
            )

        # Groq must be called exactly once (no retry on 413).
        mock_groq.assert_called_once()

    @patch.object(llm_client, "_groq_generate")
    @patch.object(llm_client, "generate_content_with_retry")
    def test_gemini_503_then_groq_success_full_cycle(self, mock_gemini, mock_groq):
        """Gemini 503 followed by Groq success returns the Groq response."""
        mock_gemini.side_effect = llm_client.GeminiDailyQuotaExceeded(
            "Gemini HTTP 503"
        )
        mock_groq.return_value = "Final research report with citations [evidence_001]"

        result = llm_client.generate_text(
            client=None,
            prompt="original prompt",
            prompt_builder=lambda **kw: "groq compacted prompt",
            prompt_kwargs={"query": "test"},
        )

        self.assertEqual(result, "Final research report with citations [evidence_001]")
        mock_gemini.assert_called()
        mock_groq.assert_called_once_with("groq compacted prompt", None)


if __name__ == "__main__":
    unittest.main()
