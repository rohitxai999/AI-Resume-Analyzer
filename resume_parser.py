"""
resume_parser.py - Resume Parsing Module
=========================================
Responsible for reading resume files and extracting raw text + structured data.

Supports:
  - Plain text files (.txt)        — file-path based
  - PDF files (.pdf) via pypdf     — file-path based
  - PDF byte streams (BytesIO)     — for Streamlit file_uploader

Future integrations:
  - DOCX support via python-docx
  - OCR for scanned/image-based PDFs via pytesseract
  - LinkedIn profile URL parsing
"""

import io
import os
import re


class ResumeParser:
    """
    Parses a resume file into structured data.

    Supports both file-path based parsing (CLI) and in-memory byte-stream
    parsing (Streamlit file_uploader). All extraction helpers are shared
    between both entry points.
    """

    SUPPORTED_EXTENSIONS = [".txt", ".pdf"]

    def __init__(self):
        """Initialize the parser. Extend here to load NLP models if needed."""
        pass

    # -------------------------------------------------------------------------
    # Public API — file-path based (CLI)
    # -------------------------------------------------------------------------

    def parse(self, file_path: str) -> dict:
        """
        Parse a resume from a file path on disk.

        Detects the file extension and routes to the appropriate reader.

        Args:
            file_path (str): Absolute or relative path to the resume file.

        Returns:
            dict: Structured resume data. See _build_parsed_dict() for keys.
        """
        ext = os.path.splitext(file_path)[1].lower()

        if ext == ".txt":
            raw_text = self._read_txt(file_path)
        elif ext == ".pdf":
            raw_text = self._read_pdf_from_path(file_path)
        else:
            print(f"[WARNING] Unsupported file type: {ext}. Attempting plain-text read.")
            raw_text = self._read_txt(file_path)

        return self._build_parsed_dict(raw_text)

    # -------------------------------------------------------------------------
    # Public API — in-memory byte stream (Streamlit)
    # -------------------------------------------------------------------------

    def parse_pdf_upload(self, file_bytes: bytes | io.BytesIO) -> dict:
        """
        Parse a PDF resume from raw bytes or a BytesIO stream.

        This is the primary entry point used by the Streamlit UI, which
        provides the uploaded file as a BytesIO object via st.file_uploader.

        Args:
            file_bytes (bytes | BytesIO): Raw PDF content from the uploader.

        Returns:
            dict: Structured resume data. See _build_parsed_dict() for keys.

        Raises:
            ValueError: If text extraction yields no content.
        """
        raw_text = self._read_pdf_from_bytes(file_bytes)
        return self._build_parsed_dict(raw_text)

    # -------------------------------------------------------------------------
    # File / Stream Readers
    # -------------------------------------------------------------------------

    def _read_txt(self, file_path: str) -> str:
        """Read a plain-text resume file from disk."""
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
        except OSError as exc:
            print(f"[ERROR] Failed to read text file: {exc}")
            return ""

    def _read_pdf_from_path(self, file_path: str) -> str:
        """
        Read a PDF resume from a file path using pypdf.

        Opens the file, wraps it in a BytesIO buffer, and delegates to
        _read_pdf_from_bytes to keep extraction logic in one place.
        """
        try:
            with open(file_path, "rb") as f:
                return self._read_pdf_from_bytes(f.read())
        except OSError as exc:
            print(f"[ERROR] Failed to open PDF file: {exc}")
            return ""

    def _read_pdf_from_bytes(self, file_bytes: bytes | io.BytesIO) -> str:
        """
        Extract plain text from a PDF byte stream using pypdf.

        pypdf is a pure-Python library, so it works without any native
        dependencies — ideal for cloud deployments and Streamlit Community Cloud.

        Args:
            file_bytes (bytes | BytesIO): Raw PDF binary content.

        Returns:
            str: Concatenated text extracted from all pages.
        """
        try:
            from pypdf import PdfReader  # pypdf >= 3.0

            # Normalise to a seekable BytesIO stream
            stream = (
                io.BytesIO(file_bytes)
                if isinstance(file_bytes, bytes)
                else file_bytes
            )

            reader = PdfReader(stream)
            pages_text: list[str] = []

            for page_num, page in enumerate(reader.pages, start=1):
                text = page.extract_text() or ""
                if text.strip():
                    pages_text.append(text)
                else:
                    # Warn but continue — some pages may be image-only
                    print(
                        f"[WARNING] Page {page_num} yielded no text. "
                        "It may be scanned/image-based."
                    )

            return "\n".join(pages_text)

        except ImportError:
            print(
                "[ERROR] pypdf is not installed. "
                "Install it with: pip install pypdf"
            )
            return ""
        except Exception as exc:
            print(f"[ERROR] PDF extraction failed: {exc}")
            return ""

    # -------------------------------------------------------------------------
    # Shared structured-data builder
    # -------------------------------------------------------------------------

    def _build_parsed_dict(self, raw_text: str) -> dict:
        """
        Convert raw extracted text into a structured data dictionary.

        This is called by both parse() and parse_pdf_upload() so that
        all extraction logic lives in one place.

        Args:
            raw_text (str): Plain text extracted from a resume.

        Returns:
            dict with keys:
              - raw_text (str)   : full extracted text
              - name (str)       : candidate name (best-effort)
              - email (str)      : first email address found
              - phone (str)      : first phone number found
              - skills (list)    : detected skill keywords
              - sections (dict)  : labelled resume sections
        """
        if not raw_text or not raw_text.strip():
            return {}

        return {
            "raw_text": raw_text,
            "name": self._extract_name(raw_text),
            "email": self._extract_email(raw_text),
            "phone": self._extract_phone(raw_text),
            "skills": self._extract_skills(raw_text),
            "sections": self._extract_sections(raw_text),
        }

    # -------------------------------------------------------------------------
    # Extraction Helpers (rule-based; upgrade to NLP/AI in future)
    # -------------------------------------------------------------------------

    def _extract_email(self, text: str) -> str:
        """Extract first email address found in the text using regex."""
        pattern = r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"
        match = re.search(pattern, text)
        return match.group(0) if match else ""

    def _extract_phone(self, text: str) -> str:
        """Extract first phone number found in the text using regex."""
        pattern = r"(\+?\d[\d\s\-().]{7,}\d)"
        match = re.search(pattern, text)
        return match.group(0).strip() if match else ""

    def _extract_name(self, text: str) -> str:
        """
        Attempt to extract the candidate's name.

        Current approach: assumes the name is on the first non-empty line.
        Future: Use a Named Entity Recognition (NER) model for accuracy.
        """
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return lines[0] if lines else ""

    def _extract_skills(self, text: str) -> list:
        """
        Match a predefined skills keyword list against the resume text.

        Future: Replace with an NLP-based skill extraction model or
                an API like OpenAI for context-aware skill detection.
        """
        # Baseline skill keywords — extend this list as needed
        skill_keywords = [
            "python", "java", "javascript", "typescript", "c++", "c#", "go", "rust",
            "sql", "nosql", "postgresql", "mysql", "mongodb", "redis",
            "react", "vue", "angular", "next.js", "node.js", "django", "flask", "fastapi",
            "docker", "kubernetes", "aws", "azure", "gcp", "terraform",
            "machine learning", "deep learning", "nlp", "computer vision",
            "tensorflow", "pytorch", "scikit-learn", "pandas", "numpy",
            "git", "ci/cd", "agile", "scrum", "rest api", "graphql",
        ]

        text_lower = text.lower()
        found_skills = [skill for skill in skill_keywords if skill in text_lower]
        return list(set(found_skills))  # deduplicate

    def _extract_sections(self, text: str) -> dict:
        """
        Split the resume into labelled sections (Education, Experience, etc.)
        by detecting common section headers.

        Returns:
            dict: { section_name: section_content }
        """
        section_headers = [
            "summary", "objective", "experience", "work experience",
            "education", "skills", "projects", "certifications",
            "awards", "publications", "languages", "interests", "references",
        ]

        sections = {}
        current_section = "header"
        current_content = []

        for line in text.splitlines():
            line_stripped = line.strip()
            line_lower = line_stripped.lower()

            # Check if this line is a section header
            if line_lower in section_headers:
                # Save previous section before starting a new one
                if current_content:
                    sections[current_section] = "\n".join(current_content).strip()
                current_section = line_lower
                current_content = []
            else:
                current_content.append(line_stripped)

        # Save the last section
        if current_content:
            sections[current_section] = "\n".join(current_content).strip()

        return sections
