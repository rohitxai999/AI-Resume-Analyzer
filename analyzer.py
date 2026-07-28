"""
analyzer.py - AI Resume Analysis Engine
=========================================
Produces a structured analysis dict from parsed resume data.

Output dict keys
----------------
  overall_score    (float)      0-100 weighted quality score
  ats_score        (float)      0-100 ATS compatibility score
  grade            (str)        Letter grade: A B C D F
  detected_skills  (list[str])  Skills found in the resume
  missing_skills   (list[str])  Common skills absent from the resume
  strengths        (list[str])  Positive observations
  weaknesses       (list[str])  Concrete problem areas
  suggestions      (list[str])  Prioritised, actionable improvements
  section_scores   (dict)       Per-dimension breakdown scores
  word_count       (int)        Total words in the resume
  ai_feedback      (str)        Narrative summary (rule-based stub;
                                swap for LLM output when ready)

Design notes
------------
- Every scoring concern is isolated in its own _score_* method.
- The public analyze() method is the only orchestration point.
- to_dict() on AnalysisResult gives the plain dict the UI consumes.
- LLM integration: replace _generate_ai_feedback() body with an
  API call — nothing else needs to change.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


# ---------------------------------------------------------------------------
# Skill taxonomy
# ---------------------------------------------------------------------------
# Organised by domain so it's easy to extend or swap for a database lookup.

_SKILL_TAXONOMY: dict[str, list[str]] = {
    "languages": [
        "python", "java", "javascript", "typescript", "c++", "c#", "c",
        "go", "rust", "kotlin", "swift", "ruby", "php", "scala", "r",
        "matlab", "bash", "powershell", "dart", "lua",
    ],
    "frontend": [
        "react", "vue", "angular", "next.js", "nuxt", "svelte", "html",
        "css", "sass", "tailwind", "webpack", "vite", "redux", "graphql",
    ],
    "backend": [
        "node.js", "django", "flask", "fastapi", "spring", "express",
        "laravel", "rails", "asp.net", "rest api", "grpc", "microservices",
    ],
    "data": [
        "sql", "postgresql", "mysql", "sqlite", "mongodb", "redis",
        "elasticsearch", "cassandra", "dynamodb", "bigquery", "snowflake",
        "pandas", "numpy", "spark", "hadoop", "kafka", "airflow",
    ],
    "ml_ai": [
        "machine learning", "deep learning", "nlp", "computer vision",
        "tensorflow", "pytorch", "scikit-learn", "keras", "hugging face",
        "langchain", "openai", "llm", "rag", "transformers", "xgboost",
    ],
    "devops_cloud": [
        "docker", "kubernetes", "aws", "azure", "gcp", "terraform",
        "ansible", "jenkins", "github actions", "ci/cd", "linux",
        "nginx", "helm", "prometheus", "grafana",
    ],
    "practices": [
        "git", "agile", "scrum", "tdd", "bdd", "code review",
        "system design", "microservices", "rest api", "graphql",
        "object-oriented", "functional programming",
    ],
}

# Flat list of every skill keyword for quick lookup
_ALL_SKILLS: list[str] = [s for domain in _SKILL_TAXONOMY.values() for s in domain]

# The subset we consider "common / expected" for benchmarking missing skills
_BENCHMARK_SKILLS: list[str] = [
    "python", "javascript", "sql", "git", "docker", "aws",
    "react", "rest api", "agile", "ci/cd", "machine learning",
    "postgresql", "typescript", "linux", "kubernetes",
]

# ATS-hostile patterns: things that trip up Applicant Tracking Systems
_ATS_RED_FLAGS: list[str] = [
    "table", "column", "header", "footer", "text box",
    "graphic", "chart", "image", "logo",
]


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class AnalysisResult:
    """
    Holds every output field produced by ResumeAnalyzer.

    Call to_dict() to get a plain Python dict — useful for JSON
    serialisation, Streamlit session state, and future API responses.
    """

    # Core scores
    overall_score: float = 0.0
    ats_score: float = 0.0
    grade: str = "N/A"

    # Skill inventory
    detected_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)

    # Qualitative feedback
    strengths: list[str] = field(default_factory=list)
    weaknesses: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)

    # Diagnostic detail
    section_scores: dict[str, float] = field(default_factory=dict)
    word_count: int = 0
    ai_feedback: str = ""

    # ------------------------------------------------------------------ #
    def to_dict(self) -> dict[str, Any]:
        """
        Serialise the result to a plain Python dictionary.

        The Streamlit UI and any future REST endpoints consume this dict
        rather than the dataclass directly, which keeps the UI layer
        decoupled from the internal data model.
        """
        return {
            "overall_score":   self.overall_score,
            "ats_score":       self.ats_score,
            "grade":           self.grade,
            "detected_skills": self.detected_skills,
            "missing_skills":  self.missing_skills,
            "strengths":       self.strengths,
            "weaknesses":      self.weaknesses,
            "suggestions":     self.suggestions,
            "section_scores":  self.section_scores,
            "word_count":      self.word_count,
            "ai_feedback":     self.ai_feedback,
        }


# ---------------------------------------------------------------------------
# Analyzer
# ---------------------------------------------------------------------------

class ResumeAnalyzer:
    """
    Scores a parsed resume across six dimensions and returns both a rich
    AnalysisResult dataclass and a plain dict via analyze_to_dict().

    Scoring dimensions and weights
    ───────────────────────────────
    contact_info   15 %   Name, email, phone present
    sections       25 %   Key sections detected (Summary, Experience,
                          Education, Skills, Projects)
    skills         25 %   Breadth and domain diversity of skill keywords
    length         15 %   Word count in the optimal 300-700 word range
    readability    10 %   Avg line length, bullet-point usage signals
    quantification 10 %   Use of numbers/metrics in experience bullets

    ATS score is computed separately across four sub-dimensions:
    keyword density, section headers, contact completeness, formatting.

    LLM hook
    ────────
    Replace _generate_ai_feedback() with an API call (OpenAI, Anthropic,
    etc.) without touching anything else.  The method signature and the
    dict key "ai_feedback" stay the same.
    """

    # ── Scoring weights (must sum to 100) ───────────────────────────────
    WEIGHTS: dict[str, int] = {
        "contact_info":    15,
        "sections":        25,
        "skills":          25,
        "length":          15,
        "readability":     10,
        "quantification":  10,
    }

    # ── Sections we expect to find in a complete resume ─────────────────
    EXPECTED_SECTIONS: list[str] = [
        "summary", "experience", "education", "skills", "projects",
    ]

    # ── Minimum distinct skills per domain to count as "covered" ────────
    _DOMAIN_COVERAGE_THRESHOLD: int = 2

    # ────────────────────────────────────────────────────────────────────
    # Initialisation
    # ────────────────────────────────────────────────────────────────────

    def __init__(self) -> None:
        """
        Set up the analyzer.

        LLM integration point — instantiate your client here:

            import os
            from openai import OpenAI
            self._llm = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

        Leave as None while using the rule-based stub.
        """
        self._llm = None   # placeholder; assign an LLM client to activate

    # ────────────────────────────────────────────────────────────────────
    # Public API
    # ────────────────────────────────────────────────────────────────────

    def analyze(self, parsed_data: dict) -> AnalysisResult:
        """
        Run the full analysis pipeline on parsed resume data.

        Args:
            parsed_data (dict): Output from ResumeParser.parse() or
                                ResumeParser.parse_pdf_upload().
                                Expected keys: raw_text, name, email,
                                phone, skills, sections.

        Returns:
            AnalysisResult: Fully populated result object.
        """
        result = AnalysisResult()
        raw_text: str = parsed_data.get("raw_text", "")
        result.word_count = len(raw_text.split())

        # ── 1. Run each scoring dimension ───────────────────────────────
        scores: dict[str, float] = {
            "contact_info":   self._score_contact_info(parsed_data, result),
            "sections":       self._score_sections(parsed_data, result),
            "skills":         self._score_skills(parsed_data, result),
            "length":         self._score_length(parsed_data, result),
            "readability":    self._score_readability(parsed_data, result),
            "quantification": self._score_quantification(parsed_data, result),
        }
        result.section_scores = {k: round(v, 1) for k, v in scores.items()}

        # ── 2. Weighted overall score ────────────────────────────────────
        result.overall_score = round(
            sum(scores[dim] * (self.WEIGHTS[dim] / 100) for dim in scores),
            1,
        )
        result.grade = self._score_to_grade(result.overall_score)

        # ── 3. ATS score (independent pipeline) ─────────────────────────
        result.ats_score = self._score_ats(parsed_data, result)

        # ── 4. Missing skills benchmark ─────────────────────────────────
        result.missing_skills = self._find_missing_skills(result.detected_skills)

        # ── 5. AI / LLM narrative feedback ──────────────────────────────
        result.ai_feedback = self._generate_ai_feedback(parsed_data, result)

        return result

    def analyze_to_dict(self, parsed_data: dict) -> dict:
        """
        Convenience wrapper — runs analyze() and returns a plain dict.

        Use this when you need JSON-serialisable output (API responses,
        Streamlit session state, caching, etc.).
        """
        return self.analyze(parsed_data).to_dict()

    # ────────────────────────────────────────────────────────────────────
    # Dimension: Contact Information  (weight 15 %)
    # ────────────────────────────────────────────────────────────────────

    def _score_contact_info(self, data: dict, result: AnalysisResult) -> float:
        """
        Award partial scores for name, email, and phone.

        Weights within this dimension:
          name  40 pts  — identity anchor, expected at the top
          email 35 pts  — primary recruiter contact channel
          phone 25 pts  — secondary contact channel
        """
        score = 0.0

        if data.get("name"):
            score += 40.0
            result.strengths.append("Full name detected at the top of the résumé")
        else:
            result.weaknesses.append("Candidate name could not be detected")
            result.suggestions.append(
                "Place your full name as the very first line of the résumé"
            )

        if data.get("email"):
            score += 35.0
            result.strengths.append("Professional email address present")
        else:
            result.weaknesses.append("No email address found")
            result.suggestions.append("Add a professional email address to the header")

        if data.get("phone"):
            score += 25.0
            result.strengths.append("Contact phone number present")
        else:
            result.suggestions.append(
                "Add a phone number — many recruiters still prefer to call first"
            )

        return score  # 0-100


    # ────────────────────────────────────────────────────────────────────
    # Dimension: Section Coverage  (weight 25 %)
    # ────────────────────────────────────────────────────────────────────

    def _score_sections(self, data: dict, result: AnalysisResult) -> float:
        """
        Check for the five expected resume sections.

        Each section is worth an equal share.  Finding all five earns 100.
        Missing sections are recorded for display and ATS scoring.
        """
        found = set(data.get("sections", {}).keys())
        present = [s for s in self.EXPECTED_SECTIONS if s in found]
        missing = [s for s in self.EXPECTED_SECTIONS if s not in found]

        if present:
            result.strengths.append(
                f"Key sections found: {', '.join(s.title() for s in present)}"
            )

        for section in missing:
            result.weaknesses.append(f'Missing "{section.title()}" section')
            result.suggestions.append(
                f'Add a "{section.title()}" section — '
                + self._section_guidance(section)
            )

        return (len(present) / len(self.EXPECTED_SECTIONS)) * 100

    @staticmethod
    def _section_guidance(section: str) -> str:
        """Return a one-line tip for each expected section."""
        guidance = {
            "summary":    "a 2-3 sentence pitch at the top goes a long way with recruiters",
            "experience": "list roles with company, title, dates, and 3-5 bullet points each",
            "education":  "include degree, institution, and graduation year",
            "skills":     "a dedicated skills block dramatically improves ATS matching",
            "projects":   "showcasing 2-3 personal or open-source projects strengthens junior resumes",
        }
        return guidance.get(section, "include this section for completeness")

    # ────────────────────────────────────────────────────────────────────
    # Dimension: Skills Breadth  (weight 25 %)
    # ────────────────────────────────────────────────────────────────────

    def _score_skills(self, data: dict, result: AnalysisResult) -> float:
        """
        Score based on total skill count AND domain diversity.

        Count score  (60 % of dimension):
          0      → 0    too sparse
          1–4    → 30   minimal
          5–9    → 60   acceptable
          10–14  → 80   good
          15+    → 100  excellent

        Diversity score  (40 % of dimension):
          Number of taxonomy domains with ≥ threshold skills covered,
          normalised to the total number of domains.

        Detected skills are written back to result.detected_skills so
        they're available to other dimensions and the UI without re-scanning.
        """
        raw_text = data.get("raw_text", "").lower()

        # ── Detect all skills via whole-word-aware matching ──────────────
        detected: list[str] = []
        for skill in _ALL_SKILLS:
            # Use word-boundary regex for multi-word skills to avoid false
            # positives (e.g. "c" matching inside "science")
            pattern = r"\b" + re.escape(skill) + r"\b"
            if re.search(pattern, raw_text):
                detected.append(skill)

        result.detected_skills = sorted(set(detected))
        count = len(result.detected_skills)

        # Count score
        if count == 0:
            count_score = 0.0
            result.weaknesses.append("No recognisable technical skills found")
            result.suggestions.append(
                "Add a Skills section listing at least 8-10 relevant technologies"
            )
        elif count < 5:
            count_score = 30.0
            result.weaknesses.append(f"Only {count} skill keyword(s) detected — very thin")
            result.suggestions.append(
                "Expand your Skills section; aim for 10+ keywords that match target job descriptions"
            )
        elif count < 10:
            count_score = 60.0
            result.strengths.append(f"{count} technical skills identified")
        elif count < 15:
            count_score = 80.0
            result.strengths.append(f"Good skill coverage: {count} technologies listed")
        else:
            count_score = 100.0
            result.strengths.append(f"Strong skill breadth: {count} technologies listed")

        # Diversity score — how many taxonomy domains have ≥ threshold matches
        covered_domains = 0
        for domain, keywords in _SKILL_TAXONOMY.items():
            hits = sum(1 for kw in keywords if kw in result.detected_skills)
            if hits >= self._DOMAIN_COVERAGE_THRESHOLD:
                covered_domains += 1

        total_domains = len(_SKILL_TAXONOMY)
        diversity_score = (covered_domains / total_domains) * 100

        if covered_domains >= 3:
            result.strengths.append(
                f"Skills span {covered_domains} technology domains (good breadth)"
            )
        elif count > 0:
            result.suggestions.append(
                "Diversify your skills across more domains "
                "(e.g. add cloud, DevOps, or data tools if relevant)"
            )

        return round(count_score * 0.6 + diversity_score * 0.4, 1)

    # ────────────────────────────────────────────────────────────────────
    # Dimension: Resume Length  (weight 15 %)
    # ────────────────────────────────────────────────────────────────────

    def _score_length(self, data: dict, result: AnalysisResult) -> float:
        """
        Score word count against the optimal 300-700 word range.

        < 150    very thin — likely missing major sections
        150-299  short — needs more detail
        300-700  optimal range
        701-900  slightly long — trim older roles
        > 900    too long for most roles
        """
        wc = result.word_count  # already computed in analyze()

        if wc < 150:
            result.weaknesses.append(f"Résumé is very short ({wc} words)")
            result.suggestions.append(
                "Expand experience bullets and add a summary — aim for 300-700 words"
            )
            return 20.0
        elif wc < 300:
            result.weaknesses.append(f"Résumé content is thin ({wc} words)")
            result.suggestions.append(
                "Elaborate on responsibilities and achievements in each role"
            )
            return 55.0
        elif wc <= 700:
            result.strengths.append(f"Optimal résumé length ({wc} words)")
            return 100.0
        elif wc <= 900:
            result.suggestions.append(
                f"Résumé is slightly long ({wc} words) — consider condensing older roles"
            )
            return 75.0
        else:
            result.weaknesses.append(f"Résumé is too long ({wc} words)")
            result.suggestions.append(
                "Trim to 1-2 pages; remove roles older than 10-15 years unless highly relevant"
            )
            return 45.0


    # ────────────────────────────────────────────────────────────────────
    # Dimension: Readability  (weight 10 %)
    # ────────────────────────────────────────────────────────────────────

    def _score_readability(self, data: dict, result: AnalysisResult) -> float:
        """
        Evaluate formatting quality through two proxies:

        1. Average line length
           < 80 chars  → good (bullet-point style)
           80-120      → acceptable
           > 120       → wall-of-text risk

        2. Bullet-point usage
           Count lines starting with common bullet markers.
           > 30 % of non-header lines bulleted → good

        TODO: integrate Flesch-Kincaid or a transformer readability model
              for deeper linguistic analysis.
        """
        raw_text = data.get("raw_text", "")
        lines = [ln for ln in raw_text.splitlines() if ln.strip()]

        if not lines:
            return 0.0

        avg_len = sum(len(ln) for ln in lines) / len(lines)

        # Bullet-point detection — covers common PDF-extracted bullet chars
        bullet_pattern = re.compile(r"^\s*([•\-\*\u2022\u2023\u25E6\u2043►▸]|\d+[\.\)])\s")
        bulleted = sum(1 for ln in lines if bullet_pattern.match(ln))
        bullet_ratio = bulleted / len(lines)

        line_score = 100.0 if avg_len < 80 else (70.0 if avg_len < 120 else 35.0)
        bullet_score = 100.0 if bullet_ratio > 0.30 else (60.0 if bullet_ratio > 0.10 else 20.0)

        if avg_len < 80:
            result.strengths.append("Clean line lengths — consistent with bullet-point formatting")
        else:
            result.suggestions.append(
                "Break long paragraphs into concise bullet points for easier scanning"
            )

        if bullet_ratio > 0.30:
            result.strengths.append(
                f"{bullet_ratio:.0%} of lines use bullet points — good for readability"
            )
        elif bullet_ratio <= 0.10:
            result.suggestions.append(
                "Use bullet points in the Experience section; "
                "recruiters spend ~7 seconds on a first pass"
            )

        return round(line_score * 0.5 + bullet_score * 0.5, 1)

    # ────────────────────────────────────────────────────────────────────
    # Dimension: Quantification  (weight 10 %)
    # ────────────────────────────────────────────────────────────────────

    def _score_quantification(self, data: dict, result: AnalysisResult) -> float:
        """
        Detect the use of numbers and metrics in experience bullets.

        Strong resumes use concrete numbers: "Reduced latency by 40 %",
        "Led team of 8", "Shipped 3 major features per sprint".

        Heuristic: count sentences/bullets containing digits.
          0     → 0    no metrics at all
          1-2   → 40   minimal
          3-5   → 70   decent
          6+    → 100  strong
        """
        raw_text = data.get("raw_text", "")

        # Split on newlines and punctuation to get bullet/sentence units
        units = re.split(r"[\n.;]", raw_text)

        # A unit is "quantified" if it contains a standalone number or percentage
        quantified_pattern = re.compile(r"\b\d+[\s%xX]|\b\d{2,}")
        quantified_count = sum(1 for u in units if quantified_pattern.search(u))

        if quantified_count == 0:
            result.weaknesses.append(
                "No measurable achievements detected — résumé lacks numbers and metrics"
            )
            result.suggestions.append(
                "Add quantified achievements: percentages, dollar amounts, team sizes, "
                "timelines (e.g. 'Reduced build time by 35 %', 'Managed \$2M budget')"
            )
            return 0.0
        elif quantified_count <= 2:
            result.suggestions.append(
                f"Only {quantified_count} quantified statement(s) found — "
                "aim for 5+ metrics across your experience bullets"
            )
            return 40.0
        elif quantified_count <= 5:
            result.strengths.append(
                f"{quantified_count} quantified achievements detected"
            )
            return 70.0
        else:
            result.strengths.append(
                f"Strong use of metrics: {quantified_count} quantified statements"
            )
            return 100.0

    # ────────────────────────────────────────────────────────────────────
    # ATS Compatibility Score  (independent pipeline)
    # ────────────────────────────────────────────────────────────────────

    def _score_ats(self, data: dict, result: AnalysisResult) -> float:
        """
        Compute an ATS (Applicant Tracking System) compatibility score.

        ATS systems parse resumes programmatically.  They fail on:
          - Missing standard section headers
          - Low keyword density (no match to job postings)
          - Incomplete contact information
          - Formatting elements they can't parse (tables, columns, images)

        Sub-dimensions and weights
        ──────────────────────────
          section_headers   30 %  standard section names present
          keyword_density   30 %  skill keyword ratio in total words
          contact_complete  25 %  name + email both present
          format_clean      15 %  no ATS-hostile layout signals

        Returns:
            float: ATS score 0-100.
        """
        raw_text = data.get("raw_text", "").lower()
        total_words = max(result.word_count, 1)

        # ── Sub-score 1: Standard section headers ────────────────────────
        # ATS parsers rely on recognising "Experience", "Education", etc.
        found_sections = set(data.get("sections", {}).keys())
        ats_sections = {"experience", "education", "skills"}
        section_hit_rate = len(ats_sections & found_sections) / len(ats_sections)
        header_score = section_hit_rate * 100

        # ── Sub-score 2: Keyword density ─────────────────────────────────
        # ATS ranks resumes by how many job-relevant keywords they contain.
        # Optimal density: 1.5 %–5 %.  Below 1.5 % = likely filtered out.
        skill_count = len(result.detected_skills)
        density = skill_count / total_words
        if density >= 0.04:
            kw_score = 100.0
        elif density >= 0.02:
            kw_score = 80.0
        elif density >= 0.01:
            kw_score = 55.0
        else:
            kw_score = 25.0
            result.suggestions.append(
                "Keyword density is low — mirror language from the target job description"
            )

        # ── Sub-score 3: Contact completeness ────────────────────────────
        has_name  = bool(data.get("name"))
        has_email = bool(data.get("email"))
        contact_score = (int(has_name) + int(has_email)) / 2 * 100

        # ── Sub-score 4: Format cleanliness ──────────────────────────────
        # Penalise if the text contains PDF-extraction artefacts that
        # suggest complex layouts ATS systems often mangle.
        red_flag_hits = sum(1 for flag in _ATS_RED_FLAGS if flag in raw_text)
        format_score = max(0.0, 100.0 - red_flag_hits * 20.0)

        ats = round(
            header_score  * 0.30
            + kw_score    * 0.30
            + contact_score * 0.25
            + format_score  * 0.15,
            1,
        )

        if ats >= 80:
            result.strengths.append(f"ATS-friendly formatting (score: {ats}/100)")
        elif ats < 60:
            result.weaknesses.append(
                f"Low ATS compatibility (score: {ats}/100) — résumé may be filtered before human review"
            )
            result.suggestions.append(
                "Use a clean single-column layout, standard section headings, "
                "and mirror keywords from the job description"
            )

        return ats


    # ────────────────────────────────────────────────────────────────────
    # Missing skills benchmark
    # ────────────────────────────────────────────────────────────────────

    def _find_missing_skills(self, detected: list[str]) -> list[str]:
        """
        Compare detected skills against the benchmark list and return
        the skills that are absent.

        This gives candidates a concrete, actionable gap list.
        The benchmark is intentionally broad; callers should filter it
        against a specific job description for best results.

        Future: replace _BENCHMARK_SKILLS with embeddings-based matching
                against an actual job description string.
        """
        detected_set = set(detected)
        return [s for s in _BENCHMARK_SKILLS if s not in detected_set]

    # ────────────────────────────────────────────────────────────────────
    # AI / LLM feedback  (rule-based stub)
    # ────────────────────────────────────────────────────────────────────

    def _generate_ai_feedback(self, data: dict, result: AnalysisResult) -> str:
        """
        Generate a short narrative summary of the resume.

        ── Rule-based stub (current behaviour) ──────────────────────────
        Returns a tier-appropriate paragraph composed from the scores and
        key findings.  Good enough for production before an LLM is wired in.

        ── LLM integration (drop-in replacement) ────────────────────────
        When self._llm is set (see __init__), this method should call it:

            prompt = self._build_llm_prompt(data, result)
            response = self._llm.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a professional resume coach. "
                            "Give concise, specific, encouraging feedback."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                max_tokens=300,
                temperature=0.4,
            )
            return response.choices[0].message.content.strip()

        The prompt builder is provided below as _build_llm_prompt().
        """
        # If an LLM client is attached, delegate immediately
        if self._llm is not None:
            return self._call_llm(data, result)

        # ── Rule-based fallback ─────────────────────────────────────────
        score = result.overall_score
        ats   = result.ats_score
        skill_count = len(result.detected_skills)
        missing_count = len(result.missing_skills)

        if score >= 85:
            tone = "This is a strong résumé overall."
        elif score >= 70:
            tone = "This résumé has a solid foundation with room to grow."
        elif score >= 55:
            tone = "This résumé needs focused improvements before it's ready to send."
        else:
            tone = "This résumé requires significant work across multiple areas."

        ats_note = (
            f"ATS compatibility is good ({ats}/100)."
            if ats >= 75
            else f"ATS compatibility needs attention ({ats}/100) — it may be filtered automatically."
        )

        skill_note = (
            f"{skill_count} skills were detected."
            if skill_count > 0
            else "No technical skills were detected."
        )

        missing_note = (
            f"Consider adding high-demand skills you have but haven't listed: "
            f"{', '.join(result.missing_skills[:5])}."
            if missing_count > 0
            else "Benchmark skill coverage looks complete."
        )

        top_suggestion = (
            f" Top priority: {result.suggestions[0]}"
            if result.suggestions
            else ""
        )

        return f"{tone} {ats_note} {skill_note} {missing_note}{top_suggestion}"

    def _call_llm(self, data: dict, result: AnalysisResult) -> str:
        """
        Delegate to the attached LLM client.

        Wrapped in a try/except so a failed API call degrades gracefully
        to the rule-based feedback rather than crashing the app.
        """
        try:
            prompt = self._build_llm_prompt(data, result)
            response = self._llm.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a professional resume coach. "
                            "Give concise, specific, encouraging feedback in 3-4 sentences."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                max_tokens=300,
                temperature=0.4,
            )
            return response.choices[0].message.content.strip()
        except Exception as exc:
            # Fall back to rule-based summary on any API error
            print(f"[WARNING] LLM call failed ({exc}); using rule-based feedback.")
            self._llm = None
            return self._generate_ai_feedback(data, result)

    @staticmethod
    def _build_llm_prompt(data: dict, result: AnalysisResult) -> str:
        """
        Construct a compact, information-rich prompt for the LLM.

        Keeps the token count low while giving the model everything it
        needs to produce useful feedback.
        """
        return (
            f"Resume score: {result.overall_score}/100 (ATS: {result.ats_score}/100).\n"
            f"Detected skills: {', '.join(result.detected_skills) or 'none'}.\n"
            f"Missing benchmark skills: {', '.join(result.missing_skills) or 'none'}.\n"
            f"Key weaknesses: {'; '.join(result.weaknesses[:3]) or 'none'}.\n\n"
            f"Here is the résumé text:\n{data.get('raw_text', '')[:3000]}\n\n"
            "Please provide a 3-4 sentence personalised review covering "
            "the strongest points, the most critical gaps, and one specific "
            "improvement the candidate should make first."
        )

    # ────────────────────────────────────────────────────────────────────
    # Utilities
    # ────────────────────────────────────────────────────────────────────

    @staticmethod
    def _score_to_grade(score: float) -> str:
        """Map a numeric score to a letter grade."""
        if score >= 90:
            return "A"
        elif score >= 80:
            return "B+"
        elif score >= 70:
            return "B"
        elif score >= 60:
            return "C"
        elif score >= 50:
            return "D"
        else:
            return "F"

    # Keep the legacy display helper so the CLI (app.py __main__ path) still works
    def display_results(self, result: AnalysisResult) -> None:
        """Pretty-print results to stdout (CLI usage)."""
        d = result.to_dict()
        print(f"  Overall Score : {d['overall_score']}/100  ({d['grade']})")
        print(f"  ATS Score     : {d['ats_score']}/100")
        print(f"  Word Count    : {d['word_count']}")
        print(f"  Skills Found  : {len(d['detected_skills'])}")
        if d["strengths"]:
            print("\n  Strengths:")
            for s in d["strengths"]:
                print(f"    ✓ {s}")
        if d["weaknesses"]:
            print("\n  Weaknesses:")
            for w in d["weaknesses"]:
                print(f"    ✗ {w}")
        if d["missing_skills"]:
            print(f"\n  Missing Skills: {', '.join(d['missing_skills'])}")
        if d["suggestions"]:
            print("\n  Suggestions:")
            for i, tip in enumerate(d["suggestions"], 1):
                print(f"    {i}. {tip}")
        if d["ai_feedback"]:
            print(f"\n  AI Feedback:\n    {d['ai_feedback']}")
