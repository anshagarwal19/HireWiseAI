import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from google.genai.errors import APIError, ServerError
from pydantic import BaseModel

from app.services.gemini_analyzer import GeminiAnalyzer, ResumeParse


class ParsedResult(BaseModel):
    value: str


class GeminiAnalyzerFallbackTests(unittest.TestCase):
    def setUp(self):
        self.analyzer = GeminiAnalyzer.__new__(GeminiAnalyzer)
        self.analyzer.model_name = "primary-model"
        self.analyzer.max_retries = 0
        self.analyzer.client = Mock()

    @patch.dict("os.environ", {"GOOGLE_GEMINI_BASE_URL": "http://127.0.0.1:24180"})
    @patch("app.services.gemini_analyzer.settings.GEMINI_API_BASE_URL", "https://generativelanguage.googleapis.com")
    @patch("app.services.gemini_analyzer.settings.GEMINI_API_KEY", "test-key")
    @patch("app.services.gemini_analyzer.genai.Client")
    def test_client_uses_explicit_google_base_url(self, client_mock):
        GeminiAnalyzer()

        client_mock.assert_called_once()
        http_options = client_mock.call_args.kwargs["http_options"]
        self.assertEqual(http_options.base_url, "https://generativelanguage.googleapis.com")

    @patch("app.services.gemini_analyzer.settings.GEMINI_FALLBACK_MODEL", "fallback-model")
    def test_503_retries_using_fallback_model(self):
        self.analyzer.max_retries = 1
        self.analyzer.client.models.generate_content.side_effect = [
            ServerError(503, {"error": {"message": "busy", "status": "UNAVAILABLE"}}),
            ServerError(503, {"error": {"message": "busy", "status": "UNAVAILABLE"}}),
            SimpleNamespace(text='{"value":"ok"}'),
        ]

        with patch("app.services.gemini_analyzer.time.sleep"):
            result = self.analyzer._make_request("prompt", ParsedResult)

        self.assertEqual(result.value, "ok")
        self.assertEqual(
            [
                call.kwargs["model"]
                for call in self.analyzer.client.models.generate_content.call_args_list
            ],
            ["primary-model", "primary-model", "fallback-model"],
        )

    @patch("app.services.gemini_analyzer.settings.GEMINI_FALLBACK_MODEL", "fallback-model")
    def test_404_tries_fallback_without_repeating_unavailable_model(self):
        self.analyzer.max_retries = 2
        self.analyzer.client.models.generate_content.side_effect = [
            APIError(404, {"error": {"message": "unmapped model", "status": "NOT_FOUND"}}),
            SimpleNamespace(text='{"value":"ok"}'),
        ]

        result = self.analyzer._make_request("prompt", ParsedResult)

        self.assertEqual(result.value, "ok")
        self.assertEqual(
            [
                call.kwargs["model"]
                for call in self.analyzer.client.models.generate_content.call_args_list
            ],
            ["primary-model", "fallback-model"],
        )

    @patch("app.services.gemini_analyzer.settings.GEMINI_FALLBACK_MODEL", "fallback-model")
    def test_non_503_error_does_not_use_fallback(self):
        self.analyzer.client.models.generate_content.side_effect = APIError(
            400, {"error": {"message": "invalid", "status": "INVALID_ARGUMENT"}}
        )

        with self.assertRaises(RuntimeError):
            self.analyzer._make_request("prompt", ParsedResult)

    def test_resume_parser_normalizes_null_text_fields_from_gemini(self):
        response_data = {
            "education": [{
                "degree": None,
                "field": None,
                "institution": None,
                "graduation_year": None,
            }],
            "experience": [{
                "title": None,
                "company": None,
                "duration": None,
                "description": None,
            }],
            "skills": {"technical": None, "soft": None, "tools": None},
            "project_highlights": [{
                "title": None,
                "description": None,
                "technologies": None,
            }],
        }
        self.analyzer.client.models.generate_content.return_value = SimpleNamespace(
            text=json.dumps(response_data)
        )

        result = self.analyzer._make_request("prompt", ResumeParse)

        self.assertEqual(result.experience[0].description, "")
        self.assertEqual(result.education[0].field, "")
        self.assertIsNone(result.education[0].graduation_year)
        self.assertEqual(result.skills.technical, [])
        self.assertEqual(result.project_highlights[0].technologies, [])

        self.analyzer.client.models.generate_content.assert_called_once_with(
            model="primary-model",
            contents="prompt",
        )

    def test_resume_with_protected_attribute_label_is_not_blocked(self):
        from app.services.redactor import redact_resume_text

        analyzer = GeminiAnalyzer.__new__(GeminiAnalyzer)
        with patch.object(analyzer, "_make_request", return_value=ResumeParse()) as make_request:
            result = analyzer.parse_resume(redact_resume_text("Caste: OBC\nPython Developer"))

        self.assertNotIn("OBC", make_request.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
