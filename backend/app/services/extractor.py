"""
Resume Parser and Job Description Analyzer

Extracts text from PDF and DOCX files, validates file types/sizes,
and provides basic structure for further AI processing.

Excludes protected attributes per fairness guidelines.
"""

import os
import re
import io
from typing import Tuple, Optional, List

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException
from docx import Document


# Allowed file types and max size
ALLOWED_EXTENSIONS = {".pdf", ".docx"}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB


def validate_file(file_path: str) -> Tuple[bool, Optional[str]]:
    """
    Validate that a file is acceptable for processing.
    
    Checks:
    - Extension is .pdf or .docx
    - File size is under 5 MB
    - File exists and is readable
    
    Returns:
        (is_valid, error_message) tuple
    """
    if not os.path.exists(file_path):
        return False, "File not found"
    
    # Check extension
    _, ext = os.path.splitext(file_path)
    if ext.lower() not in ALLOWED_EXTENSIONS:
        return False, f"Unsupported file type: {ext}. Only .pdf and .docx are allowed."
    
    # Check file size
    file_size = os.path.getsize(file_path)
    if file_size == 0:
        return False, "File is empty"
    
    if file_size > MAX_FILE_SIZE:
        return False, f"File too large: {file_size / 1024 / 1024:.1f} MB. Maximum is 5 MB."
    
    return True, None


def extract_text_from_pdf(file_path: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract text from a PDF file using pdfplumber.
    
    Returns:
        (text, error) tuple. If error is not None, text is None.
    """
    try:
        text_parts = []
        with pdfplumber.open(file_path) as pdf:
            # Check if PDF has any text
            has_text = False
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    has_text = True
                    text_parts.append(page_text)
            
            if not has_text:
                return None, "No extractable text found (scanned image-only PDF?)"
            
            full_text = "\n".join(text_parts)
            return full_text, None
    
    except PdfminerException:
        return None, "Corrupt or password-protected PDF file"
    except Exception as e:
        return None, f"Error reading PDF: {str(e)}"


def extract_text_from_docx(file_path: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract text from a DOCX file, including text in tables.
    
    Returns:
        (text, error) tuple. If error is not None, text is None.
    """
    try:
        doc = Document(file_path)
        text_parts = []
        
        # Extract text from paragraphs
        for para in doc.paragraphs:
            if para.text.strip():
                text_parts.append(para.text)
        
        # Extract text from tables
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    if cell.text.strip():
                        text_parts.append(cell.text)
        
        if not text_parts:
            return None, "No extractable text found in DOCX file"
        
        full_text = "\n".join(text_parts)
        return full_text, None
    
    except Exception as e:
        return None, f"Error reading DOCX: {str(e)}"


def extract_resume_text(
    file_path: str,
    redact: bool = True,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract text from a resume file (PDF or DOCX).
    
    Validates the file first, then extracts text.
    Returns redacted text by default. Set redact=False only for local validation;
    callers must redact before storing or sending text to an AI service.
    
    Returns:
        (redacted_text, error) tuple
    """
    # Validate file
    is_valid, error = validate_file(file_path)
    if not is_valid:
        return None, error
    
    # Get extension
    _, ext = os.path.splitext(file_path)
    
    # Extract text based on type
    if ext.lower() == ".pdf":
        text, error = extract_text_from_pdf(file_path)
    elif ext.lower() == ".docx":
        text, error = extract_text_from_docx(file_path)
    else:
        return None, "Unsupported file type"
    
    if error:
        return None, error
    
    if not text or not text.strip():
        return None, "Empty text extracted - file may be image-only or corrupt"
    
    if not redact:
        return text, None

    from . import redactor
    return redactor.redact_resume_text(text), None


def extract_jd_text(file_path: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract text from a Job Description file (PDF or DOCX).
    
    Returns extracted text without redaction (JD text is used as-is for analysis).
    
    Returns:
        (extracted_text, error) tuple
    """
    is_valid, error = validate_file(file_path)
    if not is_valid:
        return None, error
    
    _, ext = os.path.splitext(file_path)
    
    if ext.lower() == ".pdf":
        text, error = extract_text_from_pdf(file_path)
    elif ext.lower() == ".docx":
        text, error = extract_text_from_docx(file_path)
    else:
        return None, "Unsupported file type"
    
    if error:
        return None, error
    
    if not text or not text.strip():
        return None, "Empty text extracted - file may be image-only or corrupt"
    
    return text, None


if __name__ == "__main__":
    # Simple test
    import sys
    if len(sys.argv) > 1:
        file_path = sys.argv[1]
        is_valid, err = validate_file(file_path)
        if not is_valid:
            print(f"Validation error: {err}")
        else:
            print(f"File is valid: {file_path}")
    else:
        print("Usage: python -m extractor <file_path>")
