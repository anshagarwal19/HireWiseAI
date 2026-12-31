import os
import tempfile
import unittest

from app.services.extractor import extract_resume_text


class ResumeExtractorTests(unittest.TestCase):
    def test_corrupt_pdf_returns_a_clean_extraction_error(self):
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as pdf_file:
            pdf_file.write(b"not a PDF document")
            pdf_path = pdf_file.name

        try:
            text, error = extract_resume_text(pdf_path)
        finally:
            os.unlink(pdf_path)

        self.assertIsNone(text)
        self.assertEqual(error, "Corrupt or password-protected PDF file")


if __name__ == "__main__":
    unittest.main()
