"""
Redactor for resume text.

Removes protected attributes before any resume text is sent to Gemini or
any other AI service. Redaction is best-effort - patterns may miss some
instances and may occasionally match non-sensitive text.

Protected attributes per fairness guidelines:
- Name patterns (full name, last name)
- Email addresses
- Phone numbers
- Address references
- Photo/image references
- Age, date of birth
- Gender
- Religion
- Caste
- Marital status
- Nationality
"""

import re
from typing import List, Set, Pattern


# Regex patterns for protected attributes
# These are best-effort patterns - they may not catch all instances
# and may occasionally flag non-sensitive text.

NAME_PATTERNS = [
    r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3}\s+(?:Jr\.?|Sr\.?|II|III)\b",  # "John Doe Jr."
    r"\b(?:Mr\.?|Ms\.?|Mrs\.?|Dr\.?)\s+[A-Z][a-z]+\s+[A-Z][a-z]+\b",  # "Mr. John Doe"
]

EMAIL_PATTERN = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"

PHONE_PATTERNS = [
    r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b",  # US: (555) 123-4567
    r"\b\d{3}-\d{3}-\d{4}\b",
    r"\b\d{10}\b",
]

ADDRESS_PATTERNS = [
    r"\b\d+\s+[A-Za-z0-9\s,'-]+(?:Street|St|Ave|Road|Rd|Lane|Ln|Drive|Dr|Circle|Ct)\b",
    r"\b(?:City|town|village)[,\s]+[A-Za-z\s]+(?:State|Province)?(?:[,\s]\d{5})?\b",
]

GENDER_PATTERNS = [
    r"\b(female|male|woman|man|girl|boy)\b",
]

RELIGION_PATTERNS = [
    r"\b(christian|muslim|hindu|buddhist|jain|sikh|atheist|agnostic)\b",
]

CASTE_PATTERNS = [
    r"\b(general|obc|sc|st)\b",
]

MARITAL_STATUS_PATTERNS = [
    r"\b(married|single|divorced|widowed|separated)\b",
]

NATIONALITY_PATTERNS = [
    r"\b(indian|american|british|canadian|australian|chinese|japanese|korean)\b",
]

PHOTO_PATTERNS = [
    r"\b(photo|picture|img|portrait)\b",
]


class Redactor:
    """Handles redaction of protected attributes from resume text."""
    
    def __init__(self):
        # Compile all regex patterns
        self.patterns: List[Pattern] = []
        
        for pattern in NAME_PATTERNS:
            self.patterns.append(re.compile(pattern, re.IGNORECASE))
        
        self.email_pattern = re.compile(EMAIL_PATTERN, re.IGNORECASE)
        
        for pattern in PHONE_PATTERNS:
            self.patterns.append(re.compile(pattern, re.IGNORECASE))
        
        for pattern in ADDRESS_PATTERNS:
            self.patterns.append(re.compile(pattern, re.IGNORECASE))
        
        for pattern in GENDER_PATTERNS:
            self.patterns.append(re.compile(pattern, re.IGNORECASE))
        
        for pattern in RELIGION_PATTERNS:
            self.patterns.append(re.compile(pattern, re.IGNORECASE))
        
        for pattern in CASTE_PATTERNS:
            self.patterns.append(re.compile(pattern, re.IGNORECASE))
        
        for pattern in MARITAL_STATUS_PATTERNS:
            self.patterns.append(re.compile(pattern, re.IGNORECASE))
        
        for pattern in NATIONALITY_PATTERNS:
            self.patterns.append(re.compile(pattern, re.IGNORECASE))
        
        for pattern in PHOTO_PATTERNS:
            self.patterns.append(re.compile(pattern, re.IGNORECASE))
    
    def redact(self, text: str) -> str:
        """
        Redact all protected attributes from the given text.
        
        Args:
            text: The raw resume text
            
        Returns:
            Text with protected attributes replaced by placeholder markers
        """
        if not text:
            return text
        
        result = text
        
        # Redact emails first (they may appear in other patterns)
        result = self.email_pattern.sub("[EMAIL REDACTED]", result)
        
        # Redact phone numbers
        for pattern in self.patterns:
            if pattern.pattern == PHONE_PATTERNS[0] or pattern.pattern == PHONE_PATTERNS[1] or pattern.pattern == PHONE_PATTERNS[2]:
                result = pattern.sub("[PHONE REDACTED]", result)
        
        # Redact protected patterns
        for pattern in self.patterns:
            # Skip the email pattern since we already handled it
            if hasattr(pattern, 'is_email') and pattern.is_email:
                continue
            result = pattern.sub(
                lambda m: f"[{pattern.pattern.groupindex.get('match', 'REDACATED')}]", 
                result
            )
        
        # Redact photo references
        result = re.sub(PHOTO_PATTERNS[0], "[PHOTO REDACTED]", result, flags=re.IGNORECASE)
        
        return result
    
    def redact_resume_text(self, text: str) -> str:
        """
        Redact resume text, keeping only the relevant content.
        
        This is the main entry point. It removes:
        - Name patterns (best-effort)
        - Email addresses
        - Phone numbers
        - Address references
        - Gender references
        - Religion references
        - Caste references
        - Marital status references
        - Nationality references
        - Photo/image references
        
        Returns the redacted text with only professional content remaining.
        """
        if not text:
            return text
        
        result = text

        # Remove labelled protected-attribute values before general token redaction.
        result = re.sub(
            r"(?im)^\s*(?:age|dob|date of birth|gender|sex|religion|caste|race|"
            r"nationality|marital status|disability)\s*[:=-]\s*[^\r\n]*",
            "[PROTECTED ATTRIBUTE REDACTED]",
            result,
        )
        
        # 1. Redact email addresses
        result = re.sub(EMAIL_PATTERN, "[EMAIL REDACTED]", result, flags=re.IGNORECASE)
        
        # 2. Redact phone numbers
        for phone_pattern in PHONE_PATTERNS:
            result = re.sub(phone_pattern, "[PHONE REDACTED]", result, flags=re.IGNORECASE)
        
        # 3. Redact name patterns (best-effort - remove full name lines)
        for name_pattern in NAME_PATTERNS:
            result = re.sub(name_pattern, "[NAME REDACTED]", result, flags=re.IGNORECASE)
        
        # 4. Redact address references
        for address_pattern in ADDRESS_PATTERNS:
            result = re.sub(address_pattern, "[ADDRESS REDACTED]", result, flags=re.IGNORECASE)
        
        # 5. Redact gender references
        for gender_pattern in GENDER_PATTERNS:
            result = re.sub(gender_pattern, "[GENDER REDACTED]", result, flags=re.IGNORECASE)
        
        # 6. Redact religion references
        for religion_pattern in RELIGION_PATTERNS:
            result = re.sub(religion_pattern, "[RELIGION REDACTED]", result, flags=re.IGNORECASE)
        
        # 7. Redact caste references
        for caste_pattern in CASTE_PATTERNS:
            result = re.sub(caste_pattern, "[CASTE REDACTED]", result, flags=re.IGNORECASE)
        
        # 8. Redact marital status references
        for marital_pattern in MARITAL_STATUS_PATTERNS:
            result = re.sub(marital_pattern, "[MARITAL STATUS REDACTED]", result, flags=re.IGNORECASE)
        
        # 9. Redact nationality references
        for nationality_pattern in NATIONALITY_PATTERNS:
            result = re.sub(nationality_pattern, "[NATIONALITY REDACTED]", result, flags=re.IGNORECASE)
        
        # 10. Redact photo/picture references
        result = re.sub(PHOTO_PATTERNS[0], "[PHOTO REFERENCE REDACTED]", result, flags=re.IGNORECASE)
        
        # Note: Age/DOB patterns are intentionally subtle - 
        # unlabelled age/DOB information may still require human review.
        
        return result
    
    def get_redaction_summary(self) -> dict:
        """Return a summary of what redaction patterns are active."""
        return {
            "email_pattern": True,
            "phone_patterns": len(PHONE_PATTERNS),
            "name_patterns": len(NAME_PATTERNS),
            "address_patterns": len(ADDRESS_PATTERNS),
            "gender_patterns": len(GENDER_PATTERNS),
            "religion_patterns": len(RELIGION_PATTERNS),
            "caste_patterns": len(CASTE_PATTERNS),
            "marital_status_patterns": len(MARITAL_STATUS_PATTERNS),
            "nationality_patterns": len(NATIONALITY_PATTERNS),
            "photo_patterns": len(PHOTO_PATTERNS),
            "note": "Redaction is best-effort. Resume text may still contain\n"
                    "protected attributes that patterns miss. AI prompts must\n"
                    "include instructions to never use name/email/gender/etc.\n"
                    "in scoring or ranking decisions.",
        }


# Singleton instance
_redactor_instance = None


def get_redactor() -> Redactor:
    """Get the singleton redactor instance."""
    global _redactor_instance
    if _redactor_instance is None:
        _redactor_instance = Redactor()
    return _redactor_instance


def redact_resume_text(text: str) -> str:
    """Convenience function to redact resume text."""
    return get_redactor().redact_resume_text(text)


if __name__ == "__main__":
    # Simple test
    import sys
    if len(sys.argv) > 1:
        text = sys.argv[1]
        r = redact_resume_text(text)
        print("Original:")
        print(text)
        print("\nRedacted:")
        print(r)
    else:
        # Test with sample text
        sample = """
        John Doe
        john.doe@example.com
        (555) 123-4567
        123 Main Street, Cityville, CA 90210
        
        Experienced Software Engineer with 5 years of experience.
        Female candidate with Christian background.
        Married, looking for new opportunities.
        Indian national seeking senior position.
        Photo attached.
        """
        r = redact_resume_text(sample)
        print("Original:")
        print(sample)
        print("\nRedacted:")
        print(r)
        print("\nSummary:")
        for k, v in get_redactor().get_redaction_summary().items():
            if k != "note":
                print(f"  {k}: {v}")
