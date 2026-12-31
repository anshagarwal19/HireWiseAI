"""Deterministic, strict, evidence-backed resume verification and consistency checks."""

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from typing import Iterable, Optional

from app.models.candidates import ResumeReviewFinding, ResumeTimelineEntry
from app.services.redactor import redact_resume_text


# ─── Month & Date Parsing ──────────────────────────────────────────────

MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_MONTH_ALT = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
_PRESENT_ALT = r"(?:present|current|now|ongoing|till\s+date|to\s+date)"
_SEP = r"(?:\s*[-–—]+\s*|\s+to\s+)"

# Matches month-year, MM/YYYY, YYYY-MM, or YYYY ranges (supports 2-digit end year like 2024-25)
DATE_RANGE = re.compile(
    rf"(?P<start>(?:{_MONTH_ALT}\.?\s+(?:19|20)\d{{2}}|(?:19|20)\d{{2}}\s*[-/]\s*(?:0?[1-9]|1[0-2])|(?:0?[1-9]|1[0-2])/(?:19|20)\d{{2}}|(?:19|20)\d{{2}}))"
    rf"{_SEP}"
    rf"(?P<end>(?:{_PRESENT_ALT}|{_MONTH_ALT}\.?\s+(?:19|20)\d{{2}}|(?:19|20)\d{{2}}\s*[-/]\s*(?:0?[1-9]|1[0-2])|(?:0?[1-9]|1[0-2])/(?:19|20)\d{{2}}|(?:19|20)\d{{2}}|\d{{2}}))"
    rf"(?!\d)",
    re.I,
)

YEAR_RANGE = re.compile(
    r"\b(?P<start>(?:19|20)\d{2})\s*(?:[-–—]|\bto\b)\s*"
    r"(?P<end>(?:19|20)\d{2}|present|current|now)\b",
    re.I,
)

YEAR_TOKEN = re.compile(r"\b(?:19|20)\d{2}\b")
MONTH_YEAR_TOKEN = re.compile(rf"\b(?P<month>{_MONTH_ALT})\.?\s+(?P<year>(?:19|20)\d{{2}})\b", re.I)

# ─── Section & Keyword Classifiers ─────────────────────────────────────

EDUCATION_TERMS = re.compile(
    r"\b(?:education|academic|school|class\s*(?:x|10|xi|11|xii|12)|10th|12th|"
    r"ssc|sslc|hsc|matric(?:ulation)?|intermediate|puc|higher\s+secondary|"
    r"senior\s+secondary|secondary\s+school|degree|bachelor|master|b\.?\s*tech|"
    r"b\.?\s*e\.?|b\.?\s*ca|b\.?\s*sc|b\.?\s*com|b\.?\s*ba|b\.?\s*a\.?|b\.?\s*arch|"
    r"b\.?\s*pharm|m\.?\s*tech|m\.?\s*e\.?|m\.?\s*ca|m\.?\s*sc|m\.?\s*com|m\.?\s*ba|"
    r"m\.?\s*a\.?|ph\.?\s*d|diploma|polytechnic|university|college|institute)\b",
    re.I,
)
EMPLOYMENT_TERMS = re.compile(
    r"\b(?:experience|employment|professional|work\s+history|intern(?:ship)?|trainee|"
    r"engineer|developer|manager|analyst|consultant|designer|founder|director|"
    r"associate|scientist|architect|programmer|specialist|executive|lead|officer|"
    r"full[- ]?time|part[- ]?time|senior)\b",
    re.I,
)
INTERNSHIP_TERMS = re.compile(r"\b(?:intern|internship|summer\s+intern|winter\s+intern|trainee|apprentice)\b", re.I)
CERT_TERMS = re.compile(r"\b(?:certificate|certification|certified|credential|coursera|udemy|aws\s+certified|azure\s+certified)\b", re.I)

SECTION_EDUCATION = re.compile(
    r"^\s*(?:education|educational\s+background|academic\s+background|academics|qualifications)\s*:?\s*$",
    re.I,
)
SECTION_EDUCATION_PREFIX = re.compile(
    r"^\s*(?:education|educational\s+background|academic\s+background|qualifications)\b.*$",
    re.I,
)
SECTION_EMPLOYMENT = re.compile(
    r"^\s*(?:work\s+experience|professional\s+experience|employment\s+history|"
    r"experience|career\s+history|internships?|industrial\s+training)\s*:?\s*$",
    re.I,
)
SECTION_EMPLOYMENT_PREFIX = re.compile(
    r"^\s*(?:work\s+experience|professional\s+experience|employment\s+history|experience|internships?)\b.*$",
    re.I,
)
SECTION_PROJECTS = re.compile(
    r"^\s*(?:projects?|key\s+projects?|academic\s+projects?|personal\s+projects?|selected\s+projects?)\b.*$",
    re.I,
)
SECTION_CERTS = re.compile(
    r"^\s*(?:certifications?|certificates?|licenses?(?:\s*&\s*certifications?)?|courses?)\b.*$",
    re.I,
)
SECTION_SUMMARY = re.compile(
    r"^\s*(?:summary|professional\s+summary|profile|career\s+objective|objective|about(?:\s+me)?)\b.*$",
    re.I,
)
SECTION_OTHER = re.compile(
    r"^\s*(?:skills?|technical\s+skills?|projects?|certifications?|certificates?|"
    r"awards?|summary|professional\s+summary|profile|objective|career\s+objective|"
    r"contact|achievements?|languages?|interests?|hobbies|references?|declaration|"
    r"personal\s+details|courses?|publications?|volunteer(?:ing)?)\b.*$",
    re.I,
)

ROLE_WORDS = re.compile(
    r"\b(?:intern|internship|engineer|developer|manager|analyst|consultant|designer|"
    r"founder|director|associate|scientist|lead|officer|executive|architect|programmer|"
    r"trainee|specialist|coordinator|administrator)\b",
    re.I,
)
FULL_TIME = re.compile(r"\bfull[\s-]?time\b|\bregular\b", re.I)
PART_TIME_ROLE = re.compile(
    r"\b(?:part[\s-]?time|freelanc(?:e|er|ing)|contract(?:or)?|consultant|teaching\s+assistant|"
    r"research\s+assistant|\bta\b|\bra\b|volunteer|side\s+project|gig|stipend|intern(?:ship)?)\b",
    re.I,
)
FLEXIBLE_EDUCATION = re.compile(
    r"\b(?:distance|online|correspondence|part[\s-]?time|open\s+university|ignou|executive|"
    r"weekend|evening|remote\s+learning|self[- ]?paced|dual\s+degree|integrated)\b",
    re.I,
)
LATERAL_OR_DIPLOMA = re.compile(
    r"\b(?:lateral\s+entry|lateral|direct\s+second\s+year|diploma|polytechnic|d\.?\s*pharm|"
    r"credit\s+transfer|transfer\s+student)\b",
    re.I,
)
INCOMPLETE_OR_ONGOING = re.compile(
    r"\b(?:expected|planned|in\s+progress|ongoing|pursuing|present|current|now|"
    r"incomplete|dropped\s+out|dropout|discontinued|deferred|upcoming|admitted)\b",
    re.I,
)
NON_LOCATION_LABELS = re.compile(
    r"\b(?:computer\s+science|information\s+technology|data\s+science|business\s+"
    r"administration|electrical\s+engineering|mechanical\s+engineering|civil\s+"
    r"engineering|software\s+engineering|electronics|communication|artificial\s+intelligence|"
    r"machine\s+learning|finance|marketing|accounting|commerce|applications?|honou?rs?)\b",
    re.I,
)

# ─── Degree Catalog (family, level, min_months_standard, min_months_lateral) ─

DEGREE_PATTERNS: list[tuple[str, str, re.Pattern, int, int]] = [
    ("btech", "undergrad", re.compile(r"\bb\.?\s*tech\b|\bbachelor\s+of\s+technology\b|\bb\.?\s*e\.(?!\w)|\bbachelor\s+of\s+engineering\b", re.I), 42, 30),
    ("bca", "undergrad", re.compile(r"\bb\.?\s*ca\b|\bbachelor\s+of\s+computer\s+applications?\b", re.I), 30, 22),
    ("bsc", "undergrad", re.compile(r"\bb\.?\s*sc\b|\bbachelor\s+of\s+science\b", re.I), 30, 22),
    ("bcom", "undergrad", re.compile(r"\bb\.?\s*com\b|\bbachelor\s+of\s+commerce\b", re.I), 30, 22),
    ("bba", "undergrad", re.compile(r"\bb\.?\s*ba\b|\bbachelor\s+of\s+business\s+administration\b", re.I), 30, 22),
    ("ba", "undergrad", re.compile(r"\bb\.?\s*a\.(?!\w)|\bbachelor\s+of\s+arts\b", re.I), 30, 22),
    ("barch", "undergrad", re.compile(r"\bb\.?\s*arch\b|\bbachelor\s+of\s+architecture\b", re.I), 54, 42),
    ("bpharm", "undergrad", re.compile(r"\bb\.?\s*pharm\b|\bbachelor\s+of\s+pharmacy\b", re.I), 42, 30),
    ("mbbs", "undergrad", re.compile(r"\bmbbs\b", re.I), 54, 54),
    ("mtech", "postgrad", re.compile(r"\bm\.?\s*tech\b|\bmaster\s+of\s+technology\b|\bm\.?\s*e\.(?!\w)|\bmaster\s+of\s+engineering\b", re.I), 18, 18),
    ("mca", "postgrad", re.compile(r"\bm\.?\s*ca\b|\bmaster\s+of\s+computer\s+applications?\b", re.I), 18, 18),
    ("mba", "postgrad", re.compile(r"\bm\.?\s*ba\b|\bmaster\s+of\s+business\s+administration\b|\bpgdm\b", re.I), 9, 9),
    ("msc", "postgrad", re.compile(r"\bm\.?\s*sc\b|\bmaster\s+of\s+science\b", re.I), 18, 18),
    ("mcom", "postgrad", re.compile(r"\bm\.?\s*com\b|\bmaster\s+of\s+commerce\b", re.I), 18, 18),
    ("ma", "postgrad", re.compile(r"\bm\.?\s*a\.(?!\w)|\bmaster\s+of\s+arts\b", re.I), 18, 18),
    ("phd", "doctoral", re.compile(r"\bph\.?\s*d\.?\b|\bdoctor\s+of\s+philosophy\b", re.I), 24, 24),
    ("diploma", "diploma", re.compile(r"\bdiploma\b|\bpolytechnic\b", re.I), 12, 12),
]

DEGREE_LABELS = {
    "btech": "B.Tech/B.E.",
    "bca": "BCA",
    "bsc": "B.Sc",
    "bcom": "B.Com",
    "bba": "BBA",
    "ba": "B.A.",
    "barch": "B.Arch",
    "bpharm": "B.Pharm",
    "mbbs": "MBBS",
    "mtech": "M.Tech/M.E.",
    "mca": "MCA",
    "mba": "MBA/PGDM",
    "msc": "M.Sc",
    "mcom": "M.Com",
    "ma": "M.A.",
    "phd": "Ph.D",
    "diploma": "Diploma",
}

CLASS_10_PATTERN = re.compile(
    r"\b(?:class\s*(?:x|10)(?!\d|i)|10th|ssc|sslc|matric(?:ulation)?|secondary\s+school|cbse\s*x\b|icse\b)\b",
    re.I,
)
CLASS_12_PATTERN = re.compile(
    r"\b(?:class\s*(?:xii|12)|12th|hsc|intermediate|higher\s+secondary|senior\s+secondary|cbse\s*xii\b|puc)\b",
    re.I,
)

# ─── Verified Technology Launch Dates (name, regex, release_year, release_month) ─

TECH_LAUNCH_DATES: list[tuple[str, re.Pattern, int, int]] = [
    ("ChatGPT", re.compile(r"\bchat\s*-?\s*gpt\b", re.I), 2022, 11),
    ("GPT-4o", re.compile(r"\bgpt\s*-?\s*4o\b", re.I), 2024, 5),
    ("GPT-4", re.compile(r"\bgpt\s*-?\s*4\b(?!o)", re.I), 2023, 3),
    ("GPT-3.5", re.compile(r"\bgpt\s*-?\s*3\.5\b", re.I), 2022, 3),
    ("GPT-3", re.compile(r"\bgpt\s*-?\s*3\b(?!\.5)", re.I), 2020, 6),
    ("OpenAI API", re.compile(r"\bopenai\s+api\b", re.I), 2020, 6),
    ("Claude", re.compile(r"\bclaude(?:\s+(?:ai|2|3|3\.5|3\.7|4|code|opus|sonnet|haiku))?\b"), 2023, 3),
    ("Google Gemini", re.compile(r"\b(?:google\s+gemini|gemini\s+(?:api|pro|flash|ultra|1\.5|2\.0|2\.5))\b", re.I), 2023, 12),
    ("LangChain", re.compile(r"\blangchain\b", re.I), 2022, 10),
    ("LangGraph", re.compile(r"\blanggraph\b", re.I), 2024, 1),
    ("LlamaIndex", re.compile(r"\bllamaindex\b|\bgpt\s+index\b", re.I), 2022, 11),
    ("Llama 3", re.compile(r"\bllama\s*-?\s*3(?:\.\d)?\b", re.I), 2024, 4),
    ("Llama 2", re.compile(r"\bllama\s*-?\s*2\b", re.I), 2023, 7),
    ("CrewAI", re.compile(r"\bcrew\s*ai\b", re.I), 2023, 11),
    ("AutoGen", re.compile(r"\bautogen\b", re.I), 2023, 9),
    ("Midjourney", re.compile(r"\bmidjourney\b", re.I), 2022, 7),
    ("Stable Diffusion", re.compile(r"\bstable\s+diffusion\b", re.I), 2022, 8),
    ("GitHub Copilot", re.compile(r"\bgithub\s+copilot\b", re.I), 2021, 6),
    ("Hugging Face Transformers", re.compile(r"\bhugging\s*face\s+transformers\b", re.I), 2018, 10),
    ("FastAPI", re.compile(r"\bfast\s*api\b", re.I), 2018, 12),
    ("Next.js", re.compile(r"\bnext\.?js\b", re.I), 2016, 10),
    ("SvelteKit", re.compile(r"\bsvelte\s*kit\b", re.I), 2022, 12),
    ("Svelte", re.compile(r"\bsvelte\b(?!\s*kit)", re.I), 2016, 11),
    ("Tailwind CSS", re.compile(r"\btailwind(?:\s*css)?\b", re.I), 2017, 11),
    ("Vue.js", re.compile(r"\bvue\.?js\b|\bvue\s*[23]\b", re.I), 2014, 2),
    ("React", re.compile(r"\breact(?:\.?js)?\b", re.I), 2013, 5),
    ("TypeScript", re.compile(r"\btypescript\b", re.I), 2012, 10),
    ("Flutter", re.compile(r"\bflutter\b", re.I), 2017, 5),
    ("Kotlin", re.compile(r"\bkotlin\b", re.I), 2011, 7),
    ("Swift", re.compile(r"\bswift(?:ui)?\b"), 2014, 6),
    ("Golang", re.compile(r"\bgolang\b|\bgo\s+programming\b"), 2009, 11),
    ("Rust", re.compile(r"\brust(?:\s+lang(?:uage)?)?\b"), 2010, 7),
    ("Docker", re.compile(r"\bdocker\b", re.I), 2013, 3),
    ("Kubernetes", re.compile(r"\bkubernetes\b|\bk8s\b", re.I), 2014, 6),
    ("Terraform", re.compile(r"\bterraform\b", re.I), 2014, 7),
    ("PyTorch", re.compile(r"\bpytorch\b", re.I), 2016, 9),
    ("TensorFlow", re.compile(r"\btensorflow\b", re.I), 2015, 11),
    ("Keras", re.compile(r"\bkeras\b", re.I), 2015, 3),
    ("Scikit-learn", re.compile(r"\bscikit[\s-]?learn\b|\bsklearn\b", re.I), 2007, 6),
    ("Pandas", re.compile(r"\bpandas\b", re.I), 2008, 1),
    ("NumPy", re.compile(r"\bnumpy\b", re.I), 2006, 8),
    ("GraphQL", re.compile(r"\bgraphql\b", re.I), 2015, 7),
    ("Apache Kafka", re.compile(r"\b(?:apache\s+)?kafka\b", re.I), 2011, 1),
    ("Node.js", re.compile(r"\bnode\.?js\b", re.I), 2009, 5),
    ("Redis", re.compile(r"\bredis\b", re.I), 2009, 5),
    ("Supabase", re.compile(r"\bsupabase\b", re.I), 2020, 4),
    ("Vercel", re.compile(r"\bvercel\b", re.I), 2015, 11),
    ("Bun", re.compile(r"\bbun(?:\.sh|\s+runtime|\s+js)?\b"), 2022, 9),
    ("Deno", re.compile(r"\bdeno\b", re.I), 2018, 5),
    ("Astro", re.compile(r"\bastro(?:\.build|js)?\b"), 2021, 6),
    ("Java", re.compile(r"\bjava\b(?!\s*script)", re.I), 1995, 5),
    ("Python", re.compile(r"\bpython\b", re.I), 1991, 2),
]

# Non-name words commonly appearing in emails
GENERIC_EMAIL_TOKENS = {
    "mail", "email", "dev", "developer", "work", "official", "contact", "info",
    "hire", "hiring", "resume", "cv", "tech", "code", "coder", "eng", "engineer",
    "data", "ml", "ai", "career", "careers", "hello", "hey", "real", "its", "iam",
    "mr", "ms", "mrs", "dr", "the", "pro", "user", "inbox", "jobs", "job", "me",
    "my", "reach", "connect", "portfolio", "profile", "studio", "labs", "admin",
}

NON_PERSON_CREDIT_WORDS = {
    "myself", "me", "self", "team", "our", "company", "college", "university",
    "department", "institute", "students", "group", "interns", "engineers",
    "developers", "python", "java", "react", "node", "django", "flask", "fastapi",
    "tensorflow", "pytorch", "openai", "google", "microsoft", "amazon", "meta",
    "aws", "azure", "gcp", "docker", "kubernetes", "github", "gitlab", "vercel",
    "the", "an", "a", "using", "with", "for", "from", "and",
}


@dataclass(frozen=True)
class TimelineEntry:
    start: int          # start year
    end: int            # end year
    kind: str           # "education" | "employment" | "internship" | "certification"
    full_time: bool
    flexible: bool      # distance/online/part-time/correspondence/executive
    context: str
    evidence: str
    company: str
    city: str
    start_ym: tuple[int, int] = (0, 1)
    end_ym: tuple[int, int] = (0, 12)
    is_ongoing: bool = False
    is_reversed: bool = False
    has_explicit_end_month: bool = False


def _ym_to_months(ym: tuple[int, int]) -> int:
    return ym[0] * 12 + ym[1]


def _parse_date_token(
    token: str,
    ref_year: int,
    ref_month: int,
    is_end: bool,
    start_year_hint: Optional[int] = None,
) -> Optional[tuple[int, int, bool, bool]]:
    """
    Parse a date token into (year, month, is_ongoing, has_explicit_month).
    Returns None if token cannot be parsed.
    """
    raw = token.strip().strip(".,()")
    low = raw.casefold()
    if re.fullmatch(_PRESENT_ALT, low, re.I):
        return (ref_year, ref_month, True, True)

    # Month YYYY (e.g., "Jan 2024", "Sept. 2025")
    m = re.fullmatch(rf"({_MONTH_ALT})\.?\s+((?:19|20)\d{{2}})", low, re.I)
    if m:
        return (int(m.group(2)), MONTH_MAP[m.group(1).casefold()], False, True)

    # YYYY-MM or YYYY/MM
    m = re.fullmatch(r"((?:19|20)\d{2})\s*[-/]\s*(0?[1-9]|1[0-2])", raw)
    if m:
        return (int(m.group(1)), int(m.group(2)), False, True)

    # MM/YYYY
    m = re.fullmatch(r"(0?[1-9]|1[0-2])/((?:19|20)\d{2})", raw)
    if m:
        return (int(m.group(2)), int(m.group(1)), False, True)

    # YYYY
    m = re.fullmatch(r"((?:19|20)\d{2})", raw)
    if m:
        return (int(m.group(1)), 12 if is_end else 1, False, False)

    # 2-digit end year (e.g., 2024-25 -> 2025)
    if is_end and start_year_hint is not None and re.fullmatch(r"\d{2}", raw):
        century = (start_year_hint // 100) * 100
        candidate = century + int(raw)
        if candidate < start_year_hint - 20:
            candidate += 100
        return (candidate, 12, False, False)

    return None


def _parse_range_match(
    match: re.Match,
    ref_year: int,
    ref_month: int,
) -> Optional[tuple[tuple[int, int], tuple[int, int], bool, bool, bool]]:
    """Return (start_ym, end_ym, is_ongoing, is_reversed, has_explicit_end_month)."""
    start_parsed = _parse_date_token(match.group("start"), ref_year, ref_month, is_end=False)
    if not start_parsed:
        return None
    start_year, start_month, _, _ = start_parsed
    end_parsed = _parse_date_token(
        match.group("end"),
        ref_year,
        ref_month,
        is_end=True,
        start_year_hint=start_year,
    )
    if not end_parsed:
        return None
    end_year, end_month, is_ongoing, has_explicit_end_month = end_parsed
    start_ym = (start_year, start_month)
    end_ym = (end_year, end_month)
    # Ignore fake year-like tokens (e.g., CGPA 9-10 or invalid centuries)
    if not (1950 <= start_year <= 2040 and 1950 <= end_year <= 2040):
        return None
    # Guard against 2-digit numeric ranges that aren't academic spans (e.g., 2024-05 could be May 2024!)
    end_raw = match.group("end").strip()
    if re.fullmatch(r"\d{2}", end_raw) and not (0 <= end_year - start_year <= 10):
        return None
    if re.fullmatch(r"(?:0[1-9]|1[0-2])", end_raw) and start_year == 2000 + int(end_raw):
        return None
    # Reversed check: compare exact (year, month) when months are explicit, else year
    is_reversed = end_ym < start_ym if not is_ongoing else False
    return (start_ym, end_ym, is_ongoing, is_reversed, has_explicit_end_month)


def _extract_single_dates(text: str) -> list[tuple[int, int, bool]]:
    """Extract all standalone (year, month, has_explicit_month) occurrences in text."""
    results: list[tuple[int, int, bool]] = []
    used_spans: list[tuple[int, int]] = []
    for m in MONTH_YEAR_TOKEN.finditer(text):
        results.append((int(m.group("year")), MONTH_MAP[m.group("month").casefold()], True))
        used_spans.append(m.span())
    for m in YEAR_TOKEN.finditer(text):
        if any(s <= m.start() < e for s, e in used_spans):
            continue
        results.append((int(m.group(0)), 6, False))
    return results


def _finding(issue: str, evidence: str, blocks_evaluation: bool) -> ResumeReviewFinding:
    safe_evidence = redact_resume_text(evidence.strip()) if evidence.strip() else evidence
    return ResumeReviewFinding(
        issue=issue,
        evidence=safe_evidence,
        blocks_evaluation=blocks_evaluation,
    )


def _extract_label_value(text: str, label: str) -> str:
    match = re.search(
        rf"\b{label}\s*[:=-]\s*([A-Z][A-Za-z0-9&.' -]*?)(?=\s+\b(?:in|from|during|full[- ]?time|part[- ]?time)\b|[,;|()]|$)",
        text,
        re.I,
    )
    return re.sub(r"\s+", " ", match.group(1)).strip().casefold() if match else ""


def _extract_birth_info(raw_text: str, ref_date: date) -> tuple[Optional[int], Optional[int], str]:
    """
    Extract (birth_year, computed_or_explicit_age, evidence_label) from raw unredacted text.
    """
    birth_year: Optional[int] = None
    computed_age: Optional[int] = None
    explicit_age: Optional[int] = None
    evidence = ""

    # DOB / Date of Birth / Born with full date (DD/MM/YYYY, YYYY-MM-DD, DD Month YYYY, Month DD YYYY)
    dob_line_match = re.search(
        r"(?im)^\s*[^\r\n]{0,30}\b(?:date\s+of\s+birth|d\.?\s*o\.?\s*b\.?|born|birth\s*date)\b\s*[:=-]?\s*([^\r\n]{2,40})",
        raw_text,
    )
    if dob_line_match:
        val = dob_line_match.group(1).strip()
        evidence = "Date of birth field present in resume."
        # YYYY-MM-DD
        m = re.search(r"\b((?:19|20)\d{2})[-/](0?[1-9]|1[0-2])[-/](0?[1-9]|[12]\d|3[01])\b", val)
        if m:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            birth_year = y
            try:
                dob = date(y, mo, d)
                computed_age = ref_date.year - dob.year - ((ref_date.month, ref_date.day) < (dob.month, dob.day))
            except ValueError:
                computed_age = ref_date.year - y
        else:
            # DD/MM/YYYY or MM/DD/YYYY
            m = re.search(r"\b(0?[1-9]|[12]\d|3[01])[-/.](0?[1-9]|1[0-2])[-/.]((?:19|20)\d{2})\b", val)
            if m:
                d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
                if mo > 12 and d <= 12:
                    d, mo = mo, d
                birth_year = y
                try:
                    dob = date(y, mo, d)
                    computed_age = ref_date.year - dob.year - ((ref_date.month, ref_date.day) < (dob.month, dob.day))
                except ValueError:
                    computed_age = ref_date.year - y
            else:
                # Month DD, YYYY or DD Month YYYY
                m = re.search(rf"\b(?:(0?[1-9]|[12]\d|3[01])\s+)?({_MONTH_ALT})\.?\s+(?:(0?[1-9]|[12]\d|3[01]),?\s+)?((?:19|20)\d{{2}})\b", val, re.I)
                if m:
                    y = int(m.group(4))
                    mo = MONTH_MAP[m.group(2).casefold()]
                    d = int(m.group(1) or m.group(3) or 1)
                    birth_year = y
                    try:
                        dob = date(y, mo, d)
                        computed_age = ref_date.year - dob.year - ((ref_date.month, ref_date.day) < (dob.month, dob.day))
                    except ValueError:
                        computed_age = ref_date.year - y
                else:
                    # Year only: "Born 2014"
                    m = re.search(r"\b((?:19|20)\d{2})\b", val)
                    if m:
                        birth_year = int(m.group(1))
                        computed_age = ref_date.year - birth_year

    # Explicit age: "Age: 23", "23 years old", "23-year-old", "23 yrs old"
    age_match = re.search(
        r"\b(?:age\s*[:=-]?\s*(\d{1,2})\b|(\d{1,2})[\s-]?(?:years?|yrs?)[\s-]?old\b)",
        raw_text,
        re.I,
    )
    if age_match:
        val_age = int(age_match.group(1) or age_match.group(2))
        if 5 <= val_age <= 99:
            explicit_age = val_age
            if not evidence:
                evidence = f"Stated age: {val_age}."

    age = computed_age if computed_age is not None else explicit_age
    if birth_year is None and explicit_age is not None:
        birth_year = ref_date.year - explicit_age
    return birth_year, age, evidence


def _detect_section(line: str, current: str) -> str:
    if SECTION_EDUCATION.match(line):
        return "education"
    if SECTION_EMPLOYMENT.match(line):
        return "employment"
    if SECTION_PROJECTS.match(line):
        return "projects"
    if SECTION_CERTS.match(line):
        return "certifications"
    if SECTION_SUMMARY.match(line):
        return "summary"
    if SECTION_EDUCATION_PREFIX.match(line) and len(line.split()) <= 4:
        return "education"
    if SECTION_EMPLOYMENT_PREFIX.match(line) and len(line.split()) <= 4:
        return "employment"
    if SECTION_OTHER.match(line) and len(line.split()) <= 4:
        return "other"
    return current


def _timeline_entries(lines: list[str], ref_year: int, ref_month: int) -> list[TimelineEntry]:
    entries: list[TimelineEntry] = []
    section = ""
    for index, line in enumerate(lines):
        new_section = _detect_section(line, section)
        if new_section != section:
            section = new_section
            if not DATE_RANGE.search(line):
                continue

        raw_ranges = list(DATE_RANGE.finditer(line))
        if not raw_ranges:
            continue

        parsed_ranges = []
        for match in raw_ranges:
            parsed = _parse_range_match(match, ref_year, ref_month)
            if parsed:
                parsed_ranges.append((match, parsed))
        if not parsed_ranges:
            continue

        context_lines = lines[max(0, index - 1): min(len(lines), index + 2)]
        context = " | ".join(context_lines)
        is_intern = bool(INTERNSHIP_TERMS.search(line))
        is_cert = bool(section == "certifications" or CERT_TERMS.search(line))
        is_edu_line = bool(EDUCATION_TERMS.search(line))

        if section == "education" or (is_edu_line and section not in {"employment", "projects", "certifications"}):
            kind = "education"
        elif is_cert and not ROLE_WORDS.search(line):
            kind = "certification"
        elif is_intern:
            kind = "internship"
        elif section == "employment" or ROLE_WORDS.search(context) or EMPLOYMENT_TERMS.search(line):
            kind = "employment"
        elif EDUCATION_TERMS.search(context):
            kind = "education"
        else:
            continue

        is_flexible = bool(
            (kind == "education" and FLEXIBLE_EDUCATION.search(context))
            or (kind in {"employment", "internship"} and PART_TIME_ROLE.search(context))
        )
        # Note: explicit "full-time" overrides default unless flexible keyword is on the SAME line
        same_line_flexible = bool(
            (kind == "education" and FLEXIBLE_EDUCATION.search(line))
            or (kind in {"employment", "internship"} and PART_TIME_ROLE.search(line))
        )
        full_time = bool(FULL_TIME.search(context)) and not same_line_flexible
        if same_line_flexible:
            is_flexible = True

        company = _extract_label_value(line, r"(?:company|employer)")
        if not company:
            company = _extract_label_value(context, r"(?:company|employer)")
        if not company:
            company_match = re.search(
                r"\bat\s+([A-Z][A-Za-z0-9&.' -]*?)(?=\s+\b(?:in|from|as|full[- ]?time|part[- ]?time)\b|[,;|()]|$)",
                line,
            )
            if not company_match:
                company_match = re.search(
                    r"\bat\s+([A-Z][A-Za-z0-9&.' -]*?)(?=\s+\b(?:in|from|as|full[- ]?time|part[- ]?time)\b|[,;|()]|$)",
                    context,
                )
            company = company_match.group(1).strip().casefold() if company_match else ""

        city = _extract_label_value(line, r"(?:city|location)")
        if not city:
            city = _extract_label_value(context, r"(?:city|location)")
        if not city:
            city_match = re.search(
                r"\b(?:in|located in)\s+([A-Z][A-Za-z-]*(?:\s+[A-Z][A-Za-z-]*){0,2})",
                line,
            )
            if not city_match:
                city_match = re.search(
                    r"\b(?:in|located in)\s+([A-Z][A-Za-z-]*(?:\s+[A-Z][A-Za-z-]*){0,2})",
                    context,
                )
            city = city_match.group(1).strip().casefold() if city_match else ""
        if not city:
            parenthetical_city = re.search(r"\(([A-Z][A-Za-z-]*(?:\s+[A-Z][A-Za-z-]*){0,2})\)", line)
            if parenthetical_city and not YEAR_TOKEN.search(parenthetical_city.group(1)):
                city = parenthetical_city.group(1).strip().casefold()
        if not city:
            location_lines = [line] + [
                context_line for context_line in context_lines if context_line != line
            ]
            for context_line in location_lines:
                location_source = FULL_TIME.sub(
                    "",
                    re.sub(r"\([^)]*\)", "", DATE_RANGE.sub("", context_line)),
                )
                location_parts = [
                    part.strip(" \t,;|()-–—")
                    for part in location_source.split(",")
                    if part.strip(" \t,;|()-–—")
                ]
                if len(location_parts) < 2:
                    continue
                city_match = re.search(
                    r"([A-Z][A-Za-z-]*(?:\s+[A-Z][A-Za-z-]*){0,2})\s*$",
                    location_parts[-1],
                )
                if city_match and not NON_LOCATION_LABELS.search(city_match.group(1)):
                    city = city_match.group(1).casefold()
                    break

        for _, (start_ym, end_ym, is_ongoing, is_reversed, has_explicit_end_month) in parsed_ranges:
            entries.append(
                TimelineEntry(
                    start=start_ym[0],
                    end=end_ym[0],
                    kind=kind,
                    full_time=full_time,
                    flexible=is_flexible,
                    context=context,
                    evidence=line,
                    company=company,
                    city=city,
                    start_ym=start_ym,
                    end_ym=end_ym,
                    is_ongoing=is_ongoing,
                    is_reversed=is_reversed,
                    has_explicit_end_month=has_explicit_end_month,
                )
            )
    return entries


def _verified_parsed_timeline(
    raw_text: str,
    entries: Iterable[ResumeTimelineEntry],
) -> list[TimelineEntry]:
    source = " ".join(redact_resume_text(raw_text).casefold().split())
    verified: list[TimelineEntry] = []
    for raw_entry in entries:
        entry = (
            raw_entry
            if isinstance(raw_entry, ResumeTimelineEntry)
            else ResumeTimelineEntry.model_validate(raw_entry)
        )
        quote = " ".join((entry.evidence or "").casefold().split())
        if not quote or quote not in source:
            continue
        if entry.start_year is None or entry.end_year is None:
            continue
        if not re.search(rf"\b{entry.start_year}\b", quote) or not re.search(
            rf"\b{entry.end_year}\b", quote
        ):
            continue
        if entry.full_time and not FULL_TIME.search(quote):
            continue

        kind = entry.kind.casefold()
        if kind not in {"education", "employment"}:
            continue
        entity = entry.institution if kind == "education" else entry.company
        if entity and entity.casefold() not in quote:
            continue
        if entry.city and entry.city.casefold() not in quote:
            continue

        is_flexible = bool(
            (kind == "education" and FLEXIBLE_EDUCATION.search(quote))
            or (kind == "employment" and PART_TIME_ROLE.search(quote))
        )
        verified.append(
            TimelineEntry(
                start=entry.start_year,
                end=entry.end_year,
                kind=kind,
                full_time=entry.full_time and not is_flexible,
                flexible=is_flexible,
                context=quote,
                evidence=entry.evidence,
                company=entry.company.casefold(),
                city=entry.city.casefold(),
                start_ym=(entry.start_year, 1),
                end_ym=(entry.end_year, 12),
                is_ongoing=bool(re.search(_PRESENT_ALT, quote, re.I)),
                is_reversed=entry.end_year < entry.start_year,
                has_explicit_end_month=False,
            )
        )
    return verified


def _overlap(first: TimelineEntry, second: TimelineEntry) -> bool:
    if first.is_reversed or second.is_reversed:
        return False
    return max(first.start_ym, second.start_ym) < min(first.end_ym, second.end_ym)


def _supported_experience_months(entries: Iterable[TimelineEntry]) -> int:
    """Compute exact non-overlapping employment + internship months."""
    intervals = sorted(
        (_ym_to_months(entry.start_ym), _ym_to_months(entry.end_ym))
        for entry in entries
        if entry.kind in {"employment", "internship"}
        and not entry.is_reversed
        and entry.end_ym >= entry.start_ym
    )
    if not intervals:
        return 0

    total = 0
    current_start, current_end = intervals[0]
    for start, end in intervals[1:]:
        if start <= current_end:
            current_end = max(current_end, end)
        else:
            total += max(1, current_end - current_start)
            current_start, current_end = start, end
    return total + max(1, current_end - current_start)


def _clean_candidate_name_tokens(candidate_name: str, lines: list[str]) -> set[str]:
    """Build normalized name tokens from form candidate_name and resume header line."""
    tokens: set[str] = set()
    cleaned_name = re.sub(
        r"^(?:resume|cv|profile|candidate)\s*[-_#\d]*\s*",
        "",
        (candidate_name or "").strip(),
        flags=re.I,
    )
    cleaned_name = re.sub(r"\.(?:pdf|docx)$", "", cleaned_name, flags=re.I)
    for tok in re.findall(r"[A-Za-z]{2,}", cleaned_name):
        tokens.add(tok.casefold())

    # If the first line looks like a person's name (2-3 capitalized words, no email/digits/section title)
    if lines:
        first = lines[0].strip()
        if (
            not re.search(r"[@\d:|,/]", first)
            and not SECTION_OTHER.match(first)
            and not SECTION_EDUCATION.match(first)
            and not SECTION_EMPLOYMENT.match(first)
            and 2 <= len(first.split()) <= 4
        ):
            for tok in re.findall(r"[A-Za-z]{2,}", first):
                tokens.add(tok.casefold())
    return tokens


def _degree_families_in_text(text: str) -> set[tuple[str, str]]:
    """Return set of (family, level) degree tuples found in text."""
    found: set[tuple[str, str]] = set()
    for family, level, pattern, _, _ in DEGREE_PATTERNS:
        if level == "diploma":
            continue
        if pattern.search(text):
            found.add((family, level))
    return found


def _extract_cgpa_values(text: str) -> list[float]:
    values: list[float] = []
    for match in re.finditer(r"\b(?:cgpa|gpa)\s*[:=-]?\s*(\d+(?:\.\d+)?)(?:\s*/\s*10)?", text, re.I):
        val = float(match.group(1))
        if 0 < val <= 10:
            values.append(val)
    for match in re.finditer(r"\b(\d+(?:\.\d+)?)\s*(?:cgpa|gpa)\b", text, re.I):
        val = float(match.group(1))
        if 0 < val <= 10:
            values.append(val)
    return values


def _line_entry_duration_months(
    entry_start_ym: tuple[int, int],
    entry_end_ym: tuple[int, int],
    has_explicit_end_month: bool,
) -> int:
    if has_explicit_end_month:
        return _ym_to_months(entry_end_ym) - _ym_to_months(entry_start_ym)
    # Year-only span like "2024-2025": treat as (end - start) full years (12 months)
    return (entry_end_ym[0] - entry_start_ym[0]) * 12


def audit_resume(
    raw_text: str,
    parsed_education: Iterable[str] = (),
    parsed_experience: Iterable[str] = (),
    parsed_timeline: Iterable[ResumeTimelineEntry] = (),
    candidate_name: str = "",
    candidate_email: str = "",
    reference_date: Optional[date] = None,
) -> list[ResumeReviewFinding]:
    """Strictly audit resume dates, chronology, overlaps, tech launch dates, age/DOB, and consistency."""
    findings: list[ResumeReviewFinding] = []
    seen: set[tuple[str, str]] = set()
    text = raw_text or ""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    ref = reference_date or date.today()
    ref_year, ref_month = ref.year, ref.month
    ref_ym = (ref_year, ref_month)

    def add(issue: str, evidence: str, blocks_evaluation: bool = False) -> None:
        finding = _finding(issue, evidence, blocks_evaluation)
        key = (finding.issue.casefold(), finding.evidence.casefold())
        if key not in seen:
            seen.add(key)
            findings.append(finding)

    if not text.strip():
        add("No resume text is available for evidence-based evaluation.", "Resume text is empty.", True)
        return findings

    has_diploma_or_lateral = bool(LATERAL_OR_DIPLOMA.search(text))
    is_integrated_dual = bool(re.search(r"\b(?:integrated|dual\s+degree|b\.?\s*tech\s*\+\s*m\.?\s*tech)\b", text, re.I))

    # ── 1. Numeric, placeholder, contact & typo checks ────────────────
    for line in lines:
        for match in re.finditer(r"\b(?:cgpa|gpa)\s*[:=]?\s*(\d+(?:\.\d+)?)", line, re.I):
            if float(match.group(1)) > 10:
                add("CGPA/GPA is above 10.", line, True)

        for match in re.finditer(r"\b(\d{1,3}(?:\.\d+)?)\s*%", line):
            if float(match.group(1)) > 100:
                add("A percentage or performance metric exceeds 100%.", line, True)

        if re.search(r"\b(?:tbd|todo|lorem ipsum|placeholder|your name|xxxx+)\b", line, re.I):
            add("Placeholder text remains in the resume.", line, True)
        if re.search(
            r"\b(?:experiance|managment|developement|acheivement|certifcation|responsibilites)\b",
            line,
            re.I,
        ):
            add("Possible spelling error; please verify.", line)
        if re.search(r"\bmarks?\s*[:=-]\s*(?:$|[|,;])", line, re.I):
            add("A marks field is present but has no value.", line)

        for email in re.findall(r"[^@\s,;]+@[^\s,;]*", line):
            email = email.strip("()<>.")
            if "@" in email and not re.fullmatch(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", email):
                add("The resume contains a malformed email address.", line, True)
                break

        phone_match = re.search(
            r"\b(?:phone|mobile|telephone|contact number)\s*[:=-]\s*([+()\d.\-\s]{1,30})",
            line,
            re.I,
        )
        if phone_match:
            digits = re.sub(r"\D", "", phone_match.group(1))
            if digits and len(digits) < 10:
                add("The listed phone number has fewer than 10 digits.", line, True)

    # ── 2. Reversed / inverted date ranges & future dates ─────────────
    section = ""
    for line in lines:
        section = _detect_section(line, section)
        ranges_on_line = list(DATE_RANGE.finditer(line))
        has_valid_ongoing_span = False
        for match in ranges_on_line:
            parsed = _parse_range_match(match, ref_year, ref_month)
            if not parsed:
                continue
            start_ym, end_ym, is_ongoing, is_reversed, _ = parsed
            if is_reversed:
                add("A date range ends before it starts.", line, True)
            if is_ongoing or (start_ym <= ref_ym and end_ym >= ref_ym):
                has_valid_ongoing_span = True
            # Future start date on a job/internship/certificate (not expected/planned)
            if not INCOMPLETE_OR_ONGOING.search(line) and start_ym > ref_ym:
                if INTERNSHIP_TERMS.search(line) or CERT_TERMS.search(line) or section == "certifications":
                    add("An internship or certificate is dated in the future.", line, True)
                elif section == "employment" or ROLE_WORDS.search(line):
                    add("An employment role starts in the future.", line, True)

        # Single-year or non-ongoing future date check
        if not has_valid_ongoing_span and not INCOMPLETE_OR_ONGOING.search(line):
            # Ignore DOB lines for future checks unless birth year itself is future
            future_years = [int(y) for y in YEAR_TOKEN.findall(line) if int(y) > ref_year]
            if future_years:
                if INTERNSHIP_TERMS.search(line) or CERT_TERMS.search(line) or section == "certifications":
                    add("An internship or certificate is dated in the future.", line, True)
                elif section == "employment" or ROLE_WORDS.search(line):
                    add("An employment role is dated in the future.", line, True)
                elif not EDUCATION_TERMS.search(line):
                    add("A date appears to be in the future; verify it.", line)
                elif section == "education" and not ranges_on_line:
                    # Single future graduation year without "expected"/"pursuing"
                    add("A date appears to be in the future; verify it.", line)

    # ── 3. Age / DOB sanity checks ────────────────────────────────────
    birth_year, candidate_age, age_evidence = _extract_birth_info(text, ref)
    if candidate_age is not None and candidate_age < 16:
        add(
            f"Candidate age ({candidate_age}) is implausibly young for listed qualifications/employment.",
            age_evidence or "Date of birth conflicts with professional timeline.",
            True,
        )

    # ── 4. Education extraction, gaps, durations & chronology ─────────
    class_years: dict[str, int] = {}
    degree_records: list[dict] = []
    sec = ""
    for line in lines:
        sec = _detect_section(line, sec)
        range_matches = list(DATE_RANGE.finditer(line))
        parsed_first = _parse_range_match(range_matches[0], ref_year, ref_month) if range_matches else None
        all_years = [int(y) for y in YEAR_TOKEN.findall(line)]

        if CLASS_10_PATTERN.search(line):
            if parsed_first and not parsed_first[3]:
                class_years["class 10"] = parsed_first[1][0]
            elif all_years:
                class_years["class 10"] = max(all_years)
        if CLASS_12_PATTERN.search(line):
            if parsed_first and not parsed_first[3]:
                class_years["class 12"] = parsed_first[1][0]
            elif all_years:
                class_years["class 12"] = max(all_years)

        # Only extract degree records inside education section or explicit degree lines
        if sec == "education" or (
            sec not in {"employment", "projects", "certifications", "summary"}
            and EDUCATION_TERMS.search(line)
        ):
            for family, level, pattern, min_mo, min_mo_lat in DEGREE_PATTERNS:
                if not pattern.search(line):
                    continue
                is_open_or_incomplete = bool(INCOMPLETE_OR_ONGOING.search(line))
                if parsed_first:
                    start_ym, end_ym, is_ongoing, is_reversed, has_exp_end_mo = parsed_first
                    is_open_or_incomplete = is_open_or_incomplete or is_ongoing or end_ym > ref_ym
                    degree_records.append({
                        "family": family,
                        "level": level,
                        "label": DEGREE_LABELS[family],
                        "start_ym": start_ym,
                        "end_ym": end_ym,
                        "start_year": start_ym[0],
                        "end_year": end_ym[0],
                        "min_months": min_mo_lat if has_diploma_or_lateral else min_mo,
                        "has_range": True,
                        "is_reversed": is_reversed,
                        "has_exp_end_mo": has_exp_end_mo,
                        "is_ongoing": is_open_or_incomplete,
                        "line": line,
                    })
                elif all_years:
                    yr = max(all_years)
                    degree_records.append({
                        "family": family,
                        "level": level,
                        "label": DEGREE_LABELS[family],
                        "start_ym": (min(all_years), 1),
                        "end_ym": (yr, 12),
                        "start_year": min(all_years),
                        "end_year": yr,
                        "min_months": min_mo_lat if has_diploma_or_lateral else min_mo,
                        "has_range": False,
                        "is_reversed": False,
                        "has_exp_end_mo": False,
                        "is_ongoing": is_open_or_incomplete or yr > ref_year,
                        "line": line,
                    })

    class10_year = class_years.get("class 10")
    class12_year = class_years.get("class 12")

    # Class 10 vs Class 12 checks
    if class10_year is not None and class12_year is not None:
        school_evidence = " / ".join(
            line for line in lines if CLASS_10_PATTERN.search(line) or CLASS_12_PATTERN.search(line)
        )
        if class10_year > class12_year:
            add("Class 10 is dated after Class 12.", school_evidence, True)
        elif class12_year - class10_year < 2:
            gap = class12_year - class10_year
            add(
                f"Inconsistent education gap between Class 10 ({class10_year}) and Class 12 ({class12_year}): expected at least 2 years, found {gap}.",
                school_evidence,
                True,
            )
        elif class12_year - class10_year > 4:
            add(
                f"Unusual gap of {class12_year - class10_year} years between Class 10 and Class 12; verify.",
                school_evidence,
                False,
            )

    # Check DOB vs education milestones
    if birth_year is not None:
        if class10_year is not None and class10_year < birth_year + 12:
            add(
                f"Class 10 year ({class10_year}) is implausible for candidate birth year ({birth_year}).",
                age_evidence,
                True,
            )
        if class12_year is not None and class12_year < birth_year + 14:
            add(
                f"Class 12 year ({class12_year}) is implausible for candidate birth year ({birth_year}).",
                age_evidence,
                True,
            )
        for rec in degree_records:
            if rec["level"] in {"undergrad", "postgrad", "doctoral"} and rec["start_year"] < birth_year + 15:
                add(
                    f"{rec['label']} ({rec['start_year']}) is implausible for candidate birth year ({birth_year}).",
                    rec["line"],
                    True,
                )

    # Degree duration checks (e.g., 4-year B.Tech done in 1 year: 2024-2025)
    for rec in degree_records:
        if not rec["has_range"] or rec["is_reversed"] or rec["is_ongoing"]:
            continue
        duration_mo = _line_entry_duration_months(
            rec["start_ym"], rec["end_ym"], rec["has_exp_end_mo"]
        )
        if duration_mo < rec["min_months"]:
            years_shown = round(duration_mo / 12, 1)
            min_years = round(rec["min_months"] / 12, 1)
            add(
                f"{rec['label']} duration ({years_shown} yr) is shorter than the standard minimum (~{min_years} yr).",
                rec["line"],
                True,
            )

    # Degree vs Class 10 & Class 12 chronology
    degree_lines = [
        line for line in lines
        if re.search(r"\b(?:bachelor|master|b\.?\s*tech|b\.?\s*com|b\.?\s*e\.|b\.?\s*ca|b\.?\s*sc|m\.?\s*tech|m\.?\s*com|m\.?\s*ca|m\.?\s*sc|m\.?\s*ba)\b", line, re.I)
    ]
    degree_years = [int(y) for line in degree_lines for y in YEAR_TOKEN.findall(line)]
    if class10_year is not None and degree_years and min(degree_years) < class10_year:
        add("A degree is dated before the Class 10 completion year.", " / ".join(degree_lines), True)

    for rec in degree_records:
        if rec["level"] == "undergrad" and class12_year is not None and rec["start_year"] < class12_year:
            add(
                f"{rec['label']} starts before Class 12 completion ({class12_year}).",
                rec["line"],
                True,
            )
        if rec["level"] in {"postgrad", "doctoral"}:
            if class12_year is not None and rec["start_year"] < class12_year:
                add(
                    f"{rec['label']} is dated before Class 12 completion ({class12_year}).",
                    rec["line"],
                    True,
                )
            if not is_integrated_dual:
                ug_records = [u for u in degree_records if u["level"] == "undergrad"]
                for ug in ug_records:
                    if rec["start_year"] < ug["end_year"] or rec["end_year"] < ug["end_year"]:
                        add(
                            f"{rec['label']} ({rec['start_year']}-{rec['end_year']}) is dated before {ug['label']} ({ug['start_year']}-{ug['end_year']}) was completed.",
                            f"{rec['line']} / {ug['line']}",
                            True,
                        )
                        break

    # ── 5. Summary / Header vs Education conflicts (degree, CGPA, "final year") ─
    education_start = next(
        (index for index, line in enumerate(lines) if SECTION_EDUCATION_PREFIX.search(line) and len(line.split()) <= 5),
        None,
    )
    education_lines: list[str] = []
    declaration_lines: list[str] = []
    if education_start is not None:
        for line in lines[education_start + 1:]:
            if (
                SECTION_EMPLOYMENT.match(line)
                or (SECTION_OTHER.match(line) and len(line.split()) <= 4)
                or (SECTION_EMPLOYMENT_PREFIX.match(line) and len(line.split()) <= 4)
            ):
                break
            education_lines.append(line)
        declaration_lines = lines[:education_start]

    if education_lines and declaration_lines:
        degree_declarations = " ".join(declaration_lines)
        education_text = " ".join(education_lines)

        # Degree family mismatch (all undergrad & postgrad families)
        decl_degrees = _degree_families_in_text(degree_declarations)
        edu_degrees = _degree_families_in_text(education_text)
        for level in ("undergrad", "postgrad"):
            decl_level = {f for f, lv in decl_degrees if lv == level}
            edu_level = {f for f, lv in edu_degrees if lv == level}
            if decl_level and edu_level and decl_level.isdisjoint(edu_level):
                add(
                    "The stated degree conflicts with the Education section.",
                    " / ".join(
                        line for line in declaration_lines + education_lines
                        if any(pat.search(line) for _, lv, pat, _, _ in DEGREE_PATTERNS if lv == level)
                    )[:300],
                    True,
                )
                break

        # CGPA / GPA mismatch between summary/header and Education section
        decl_cgpas = _extract_cgpa_values(degree_declarations)
        edu_cgpas = _extract_cgpa_values(education_text)
        if decl_cgpas and edu_cgpas:
            for claimed in decl_cgpas:
                if not any(abs(claimed - edu_val) <= 0.25 for edu_val in edu_cgpas):
                    ev_lines = [
                        line for line in declaration_lines + education_lines
                        if re.search(r"\b(?:cgpa|gpa)\b", line, re.I)
                    ]
                    add(
                        f"CGPA/GPA in summary ({claimed}) conflicts with Education section ({', '.join(str(v) for v in edu_cgpas)}).",
                        " / ".join(ev_lines)[:300],
                        True,
                    )
                    break

    # "Final year" / "currently pursuing" contradiction vs ended degree
    claims_final_or_current_study = bool(
        re.search(r"\bfinal[\s-]?year\b|\bcurrently\s+(?:studying|pursuing)\b", text, re.I)
    )
    if claims_final_or_current_study and degree_records:
        latest_degree = max(degree_records, key=lambda r: r["end_ym"])
        has_active_or_future = any(
            r["is_ongoing"] or r["end_year"] > ref_year or (r["end_year"] == ref_year and r["has_exp_end_mo"] and r["end_ym"] >= ref_ym)
            for r in degree_records
        )
        if not has_active_or_future and (
            latest_degree["end_year"] < ref_year
            or (latest_degree["end_year"] == ref_year and (latest_degree["end_ym"] < ref_ym or ref_month >= 9))
        ):
            claim_line = next(
                (line for line in lines if re.search(r"\bfinal[\s-]?year\b|\bcurrently\s+(?:studying|pursuing)\b", line, re.I)),
                latest_degree["line"],
            )
            add(
                f"Resume claims final-year/current study, but {latest_degree['label']} ended in {latest_degree['end_year']}.",
                f"{claim_line} / {latest_degree['line']}",
                True,
            )

    # ── 6. Timeline construction & overlap verification ───────────────
    timeline = _timeline_entries(lines, ref_year, ref_month)
    for parsed_entry in _verified_parsed_timeline(text, parsed_timeline):
        if not any(
            existing.kind == parsed_entry.kind
            and existing.start == parsed_entry.start
            and existing.end == parsed_entry.end
            and existing.company == parsed_entry.company
            and existing.city == parsed_entry.city
            for existing in timeline
        ):
            timeline.append(parsed_entry)

    # Employment / internship vs Class 10, Class 12 & DOB
    for entry in timeline:
        if entry.kind in {"employment", "internship"}:
            if birth_year is not None and entry.start < birth_year + 14:
                add(
                    f"Work/internship ({entry.start}) is implausible for candidate birth year ({birth_year}).",
                    entry.evidence,
                    True,
                )
            if entry.kind == "internship":
                if class12_year is not None and entry.start < class12_year:
                    add(
                        f"An internship ({entry.start}) predates Class 12 completion ({class12_year}).",
                        entry.evidence,
                        True,
                    )
                elif class10_year is not None and entry.start < class10_year:
                    add(
                        f"An internship ({entry.start}) predates Class 10 completion ({class10_year}).",
                        entry.evidence,
                        True,
                    )
            if class10_year is not None and entry.start < class10_year:
                if re.search(r"\b(?:senior|manager|director)\b", entry.context, re.I):
                    add("A senior-level job is dated before the Class 10 completion year.", entry.evidence, True)

    # Overlapping timeline entries
    for index, first in enumerate(timeline):
        for second in timeline[index + 1:]:
            if first.flexible or second.flexible or not _overlap(first, second):
                continue
            if not first.full_time or not second.full_time:
                continue
            if first.kind == second.kind == "education":
                if first.city and second.city and first.city != second.city:
                    add(
                        "Overlapping full-time degrees are listed in different cities.",
                        f"{first.evidence} / {second.evidence}",
                        True,
                    )
                elif not is_integrated_dual:
                    add(
                        "Overlapping full-time degrees are listed concurrently.",
                        f"{first.evidence} / {second.evidence}",
                        True,
                    )
            elif first.kind == second.kind == "employment":
                if re.search(r"\bintern\b", first.context + second.context, re.I):
                    continue
                if first.company and second.company and first.company != second.company:
                    if first.city and second.city and first.city != second.city:
                        add(
                            "Overlapping full-time jobs are listed at different companies and cities.",
                            f"{first.evidence} / {second.evidence}",
                            True,
                        )
            elif {first.kind, second.kind} == {"education", "employment"}:
                add(
                    "Full-time employment overlaps a full-time degree.",
                    f"{first.evidence} / {second.evidence}",
                    True,
                )

    # ── 7. Technology launch-date & duration checks (with context date inheritance) ─
    active_section = ""
    active_header_dates: list[tuple[int, int, bool]] = []
    for line in lines:
        new_sec = _detect_section(line, active_section)
        if new_sec != active_section:
            active_section = new_sec
            active_header_dates = []

        line_dates = _extract_single_dates(line)
        line_ranges = [
            parsed for m in DATE_RANGE.finditer(line)
            if (parsed := _parse_range_match(m, ref_year, ref_month)) is not None
        ]
        # Treat lines with a date range (role/cert/project header) as updating the active context
        if line_ranges:
            active_header_dates = [
                (r[0][0], r[0][1], r[0][1] != 1 or bool(MONTH_YEAR_TOKEN.search(line)))
                for r in line_ranges
            ]
        elif (
            active_section in {"certifications", "projects", "employment"}
            and line_dates
            and not line.startswith(("-", "•", "*"))
        ):
            active_header_dates = line_dates

        # Dates applicable to this line (explicit on line take precedence, else inherit header date for bullets)
        dates_to_check = line_dates if line_dates else (
            active_header_dates if (line.startswith(("-", "•", "*")) or active_section in {"employment", "projects", "certifications"}) else []
        )

        # Claimed years on this line: "25 years of Java", "5+ yrs LangGraph"
        claimed_tech_durations = [
            int(val) for val in re.findall(r"\b(\d{1,2})\+?\s*(?:years?|yrs?)\b", line, re.I)
        ]

        for tech_name, tech_pat, rel_year, rel_month in TECH_LAUNCH_DATES:
            if not tech_pat.search(line):
                continue
            # Check age vs claimed duration for this technology (e.g., 25 yrs Java at age 23)
            if candidate_age is not None and claimed_tech_durations:
                max_possible_by_age = candidate_age - 10
                for claimed in claimed_tech_durations:
                    if claimed > max_possible_by_age:
                        add(
                            f"Claimed {claimed} years of {tech_name} is impossible for candidate age ({candidate_age}).",
                            line,
                            True,
                        )
                        break

            # Check launch date vs claimed duration
            max_possible_by_launch = (ref_year - rel_year) + 1
            if any(claimed > max_possible_by_launch for claimed in claimed_tech_durations):
                add(
                    f"The {tech_name.lower()} usage date or duration predates its launch ({rel_year}).",
                    line,
                    True,
                )
                continue

            # Check launch date vs dated usage (year + month accuracy)
            for yr, mo, has_mo in dates_to_check:
                if yr < rel_year or (has_mo and yr == rel_year and mo < rel_month):
                    add(
                        f"The {tech_name.lower()} usage date ({yr}) predates its launch ({rel_year}-{rel_month:02d}).",
                        line,
                        True,
                    )
                    break

    # ── 8. Experience claim vs month-accurate dated work history ──────
    total_months = _supported_experience_months(timeline)
    total_experience = round(total_months / 12, 1)
    claim_matches = list(re.finditer(
        r"\b(\d{1,2})\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:(?:professional|work|industry|hands[- ]?on|software)\s+)?experience\b"
        r"|\bexperience\s*[:=-]\s*(\d{1,2})\+?\s*(?:years?|yrs?)\b",
        text,
        re.I,
    ))
    for claim in claim_matches:
        years_claimed = int(claim.group(1) or claim.group(2))
        if candidate_age is not None and years_claimed > candidate_age - 10:
            evidence = next(
                (line for line in lines if claim.group(0).casefold() in line.casefold()),
                claim.group(0),
            )
            add(
                f"Claimed {years_claimed}+ years of experience is impossible for candidate age ({candidate_age}).",
                evidence,
                True,
            )
        elif timeline and years_claimed > total_experience + 1.0:
            evidence = next(
                (line for line in lines if claim.group(0).casefold() in line.casefold()),
                claim.group(0),
            )
            shown = int(total_experience) if total_experience == int(total_experience) else total_experience
            add(
                f"The resume claims {years_claimed}+ years of experience, but dated roles support about {shown}.",
                evidence,
                True,
            )
            break

    if re.search(r"\bfresher\b", text, re.I) and re.search(
        r"\b(?:senior\s+manager|senior\s+director|[5-9]\s*\+?\s*years?|\d{2}\s*\+?\s*years?)\b", text, re.I
    ):
        evidence = " / ".join(
            line for line in lines
            if re.search(r"\bfresher\b|\b(?:senior\s+manager|senior\s+director|[5-9]\s*\+?\s*years?|\d{2}\s*\+?\s*years?)\b", line, re.I)
        )
        add("Fresher status conflicts with senior-level experience claims.", evidence, True)

    # ── 9. Identity & attribution checks (email name mismatch, project credit) ─
    name_tokens = _clean_candidate_name_tokens(candidate_name, lines)
    if name_tokens:
        emails_to_check = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
        if candidate_email and "@" in candidate_email:
            emails_to_check.append(candidate_email.strip())

        for em in dict.fromkeys(e.casefold() for e in emails_to_check):
            local = em.split("@", 1)[0]
            # Look for clear two-part name emails like first.last@ or first_last@
            parts = [
                p for p in re.split(r"[._-]+", re.sub(r"\d+", "", local))
                if len(p) >= 3 and p.isalpha() and p not in GENERIC_EMAIL_TOKENS
            ]
            if len(parts) >= 2:
                matches_candidate = any(
                    part == nt or (len(part) >= 3 and len(nt) >= 3 and (nt.startswith(part) or part.startswith(nt)))
                    for part in parts
                    for nt in name_tokens
                )
                if not matches_candidate:
                    add(
                        "The email address appears to belong to a different person than the candidate name.",
                        "Email local-part does not match candidate name.",
                        True,
                    )
                    break

        # Project credits another person ("built by Rahul Verma", "author: Amit Sharma", etc.)
        proj_sec = ""
        for line in lines:
            proj_sec = _detect_section(line, proj_sec)
            if proj_sec != "projects" and not re.search(r"\b(?:project|github|repo(?:sitory)?|credit)\b", line, re.I):
                continue
            for credit_match in re.finditer(
                r"\b(?:built|developed|created|authored|submitted|designed|made|coded|owned)\s+by\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b"
                r"|\b(?:author|owner|credits?|submitted\s+by|created\s+by)\s*[:=-]\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b",
                line,
            ):
                credited = (credit_match.group(1) or credit_match.group(2) or "").strip()
                credited_tokens = [t.casefold() for t in credited.split()]
                if not credited_tokens or any(t in NON_PERSON_CREDIT_WORDS for t in credited_tokens):
                    continue
                if not any(ct in name_tokens for ct in credited_tokens):
                    add(
                        f"A project appears to credit another person ({credited}).",
                        line,
                        True,
                    )
                    break

    # ── 10. Extraction completeness (advisory) ────────────────────────
    if not list(parsed_education):
        add("No education details were extracted; verify the resume.", "No education details were extracted.")
    if not list(parsed_experience):
        add(
            "No employment history was extracted; verify whether this is a fresher profile.",
            "No employment history was extracted.",
        )

    # ── 11. Duplicate projects / certificates ─────────────────────────
    named_entries: dict[str, list[str]] = {}
    for line in lines:
        entry_match = re.match(
            r"\s*(?:project|certificate|certification)\s*[:=-]\s*(.+)",
            line,
            re.I,
        )
        if not entry_match:
            continue
        entry_name = re.sub(r"\([^)]*\)", "", entry_match.group(1))
        entry_name = YEAR_TOKEN.sub("", entry_name)
        entry_name = re.split(r"\s+(?:[-–—|:])", entry_name, maxsplit=1)[0]
        normalized_name = re.sub(r"\W+", " ", entry_name.casefold()).strip()
        if normalized_name:
            named_entries.setdefault(normalized_name, []).append(line)
    for duplicate_lines in named_entries.values():
        if len(duplicate_lines) > 1:
            add(
                "A certificate or project entry is duplicated.",
                " / ".join(duplicate_lines[:2]),
                True,
            )
            break

    normalized_lines = [re.sub(r"\W+", " ", line.casefold()).strip() for line in lines]
    duplicate_counts = Counter(normalized_lines)
    for index, normalized in enumerate(normalized_lines):
        if normalized and duplicate_counts[normalized] > 1 and re.search(
            r"\b(?:certificate|certification|project)\b", lines[index], re.I
        ):
            add("A certificate or project entry is duplicated.", lines[index], True)
            break

    # ── 12. Mixed date formats (advisory — only when genuinely inconsistent) ─
    has_numeric_dmy = bool(re.search(r"\b\d{1,2}[/-]\d{1,2}[/-](?:19|20)\d{2}\b", text))
    has_month_name = bool(re.search(rf"\b{_MONTH_ALT}\.?\s+(?:19|20)\d{{2}}\b", text, re.I))
    has_bare_year_range = bool(re.search(r"\b(?:19|20)\d{2}\s*[-–—]\s*(?:19|20)\d{2}\b", text))
    if sum([has_numeric_dmy, has_month_name, has_bare_year_range]) >= 3 or (has_numeric_dmy and has_month_name):
        add("The resume uses mixed date formats; standardize them.", "Multiple date formats found.")

    # ── 13. Stuffed skills section (advisory) ─────────────────────────
    skills_start = next(
        (index for index, line in enumerate(lines) if re.fullmatch(r"\s*(?:technical\s+)?skills?\s*:?\s*", line, re.I)),
        None,
    )
    if skills_start is not None:
        skills_lines = []
        for line in lines[skills_start + 1:]:
            if SECTION_OTHER.match(line) or SECTION_EDUCATION.match(line) or SECTION_EMPLOYMENT.match(line):
                break
            skills_lines.append(line)
        skill_count = sum(
            len([value for value in re.split(r"[,;|]", line) if value.strip()])
            for line in skills_lines
        )
        if skill_count >= 60:
            add(
                "The skills list contains 60 or more entries; verify they are actually held.",
                " / ".join(skills_lines[:3]),
            )

    return findings
