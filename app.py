"""
app.py - AI Resume Analyzer  ·  Streamlit Dashboard
=====================================================
Run with:
    streamlit run app.py

Architecture
------------
  render_*()   Pure UI functions — take data, produce widgets.
               None of them call the parser or analyzer directly.

  main()       Orchestrates state: upload → parse → analyze → render.
               Single source of truth for the data flow.

  _css()       Returns the full custom stylesheet injected once at startup.
               Editing styles lives here, not scattered across widgets.
"""

from __future__ import annotations

import streamlit as st

from resume_parser import ResumeParser
from analyzer import ResumeAnalyzer


# ─────────────────────────────────────────────────────────────────────────────
# Page config  (must be the FIRST Streamlit call in the file)
# ─────────────────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="AI Resume Analyzer",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ─────────────────────────────────────────────────────────────────────────────
# Cached singletons
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_resource
def get_parser() -> ResumeParser:
    return ResumeParser()

@st.cache_resource
def get_analyzer() -> ResumeAnalyzer:
    return ResumeAnalyzer()


# ─────────────────────────────────────────────────────────────────────────────
# Custom CSS
# ─────────────────────────────────────────────────────────────────────────────

def _inject_css() -> None:
    """
    Inject a single stylesheet that drives the SaaS dashboard aesthetic.

    Design tokens
    -------------
    --accent      Primary brand colour (indigo)
    --accent-alt  Secondary accent (violet) for ATS score
    --success     Green for strengths
    --warning     Amber for suggestions
    --danger      Red for weaknesses
    --card-bg     Slightly elevated surface over the page background
    --border      Subtle card border
    """
    st.markdown(
        """
        <style>
        /* ── Google Font ─────────────────────────────────────────── */
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        html, body, [class*="css"] {
            font-family: 'Inter', sans-serif;
        }

        /* ── Design tokens ───────────────────────────────────────── */
        :root {
            --accent:     #6366f1;
            --accent-alt: #8b5cf6;
            --success:    #22c55e;
            --warning:    #f59e0b;
            --danger:     #ef4444;
            --card-bg:    rgba(255,255,255,0.04);
            --border:     rgba(255,255,255,0.09);
            --radius:     14px;
        }

        /* ── Hide default Streamlit chrome ───────────────────────── */
        #MainMenu, footer, header { visibility: hidden; }
        .block-container { padding-top: 1.8rem; padding-bottom: 2rem; }

        /* ── Hero header ─────────────────────────────────────────── */
        .hero {
            background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 50%, #a78bfa 100%);
            border-radius: var(--radius);
            padding: 2.2rem 2.5rem;
            margin-bottom: 1.8rem;
            color: #fff;
        }
        .hero h1 {
            font-size: 2rem;
            font-weight: 700;
            margin: 0 0 0.35rem 0;
            letter-spacing: -0.5px;
        }
        .hero p {
            font-size: 1rem;
            opacity: 0.88;
            margin: 0;
        }

        /* ── Card ────────────────────────────────────────────────── */
        .card {
            background: var(--card-bg);
            border: 1px solid var(--border);
            border-radius: var(--radius);
            padding: 1.4rem 1.6rem;
            margin-bottom: 1.2rem;
        }
        .card-title {
            font-size: 0.72rem;
            font-weight: 600;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            opacity: 0.55;
            margin-bottom: 0.8rem;
        }

        /* ── Score ring ──────────────────────────────────────────── */
        .score-ring-wrap {
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 0.5rem;
        }
        .score-ring {
            position: relative;
            width: 110px;
            height: 110px;
        }
        .score-ring svg { transform: rotate(-90deg); }
        .score-ring .ring-bg   { fill: none; stroke: rgba(255,255,255,0.08); stroke-width: 8; }
        .score-ring .ring-fill { fill: none; stroke-width: 8; stroke-linecap: round;
                                  transition: stroke-dashoffset 0.6s ease; }
        .score-ring .ring-label {
            position: absolute;
            inset: 0;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            gap: 0;
        }
        .score-ring .ring-num {
            font-size: 1.55rem;
            font-weight: 700;
            line-height: 1;
        }
        .score-ring .ring-sub {
            font-size: 0.62rem;
            opacity: 0.55;
            letter-spacing: 0.05em;
            text-transform: uppercase;
        }
        .score-ring-title {
            font-size: 0.78rem;
            font-weight: 600;
            opacity: 0.7;
            text-align: center;
        }

        /* ── Grade badge ─────────────────────────────────────────── */
        .grade-badge {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 52px;
            height: 52px;
            border-radius: 50%;
            font-size: 1.4rem;
            font-weight: 700;
            background: linear-gradient(135deg, var(--accent), var(--accent-alt));
            color: #fff;
            box-shadow: 0 4px 14px rgba(99,102,241,0.4);
        }

        /* ── Stat pill ───────────────────────────────────────────── */
        .stat-pill {
            display: flex;
            align-items: center;
            gap: 0.55rem;
            padding: 0.55rem 0.85rem;
            background: var(--card-bg);
            border: 1px solid var(--border);
            border-radius: 999px;
            font-size: 0.82rem;
            font-weight: 500;
        }
        .stat-pill .dot {
            width: 8px; height: 8px;
            border-radius: 50%;
            flex-shrink: 0;
        }

        /* ── Skill badge ─────────────────────────────────────────── */
        .badge {
            display: inline-block;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 500;
            margin: 3px;
            line-height: 1.6;
        }
        .badge-green  { background: rgba(34,197,94,0.15);  color: #4ade80; border: 1px solid rgba(34,197,94,0.25); }
        .badge-amber  { background: rgba(245,158,11,0.15); color: #fbbf24; border: 1px solid rgba(245,158,11,0.25); }
        .badge-red    { background: rgba(239,68,68,0.15);  color: #f87171; border: 1px solid rgba(239,68,68,0.25); }
        .badge-indigo { background: rgba(99,102,241,0.15); color: #a5b4fc; border: 1px solid rgba(99,102,241,0.25); }
        .badge-slate  { background: rgba(148,163,184,0.12);color: #94a3b8; border: 1px solid rgba(148,163,184,0.2); }

        /* ── Feedback items ──────────────────────────────────────── */
        .feedback-item {
            display: flex;
            align-items: flex-start;
            gap: 0.65rem;
            padding: 0.6rem 0;
            border-bottom: 1px solid var(--border);
            font-size: 0.86rem;
            line-height: 1.5;
        }
        .feedback-item:last-child { border-bottom: none; }
        .feedback-icon { font-size: 1rem; flex-shrink: 0; margin-top: 1px; }

        /* ── Dimension bar ───────────────────────────────────────── */
        .dim-row {
            display: flex;
            align-items: center;
            gap: 0.75rem;
            margin-bottom: 0.65rem;
            font-size: 0.82rem;
        }
        .dim-label { width: 148px; flex-shrink: 0; opacity: 0.75; }
        .dim-track {
            flex: 1;
            height: 7px;
            background: rgba(255,255,255,0.07);
            border-radius: 999px;
            overflow: hidden;
        }
        .dim-fill {
            height: 100%;
            border-radius: 999px;
            background: linear-gradient(90deg, var(--accent), var(--accent-alt));
            transition: width 0.5s ease;
        }
        .dim-score { width: 36px; text-align: right; opacity: 0.65; flex-shrink: 0; }

        /* ── Contact chip ────────────────────────────────────────── */
        .contact-chip {
            display: flex;
            align-items: center;
            gap: 0.6rem;
            padding: 0.5rem 0.8rem;
            border-radius: 10px;
            background: var(--card-bg);
            border: 1px solid var(--border);
            font-size: 0.82rem;
            margin-bottom: 0.5rem;
            word-break: break-all;
        }
        .contact-icon { font-size: 1rem; flex-shrink: 0; }

        /* ── AI feedback box ─────────────────────────────────────── */
        .ai-box {
            background: linear-gradient(135deg,
                rgba(99,102,241,0.12) 0%,
                rgba(139,92,246,0.08) 100%);
            border: 1px solid rgba(99,102,241,0.25);
            border-radius: var(--radius);
            padding: 1.2rem 1.5rem;
            font-size: 0.88rem;
            line-height: 1.7;
        }

        /* ── Upload zone override ────────────────────────────────── */
        [data-testid="stFileUploader"] {
            border: 2px dashed rgba(99,102,241,0.4) !important;
            border-radius: var(--radius) !important;
            background: rgba(99,102,241,0.04) !important;
            padding: 1rem !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# ─────────────────────────────────────────────────────────────────────────────
# HTML helpers
# ─────────────────────────────────────────────────────────────────────────────

def _score_ring(value: float, label: str, colour: str) -> str:
    """
    Return HTML for a circular SVG score ring.

    Args:
        value   Score 0-100.
        label   Small caption below the number, e.g. "Overall".
        colour  CSS colour for the filled arc stroke.
    """
    radius = 46
    circumference = 2 * 3.14159 * radius
    filled = circumference * (value / 100)
    gap = circumference - filled

    return f"""
    <div class="score-ring-wrap">
      <div class="score-ring">
        <svg width="110" height="110" viewBox="0 0 110 110">
          <circle class="ring-bg"   cx="55" cy="55" r="{radius}"/>
          <circle class="ring-fill" cx="55" cy="55" r="{radius}"
            stroke="{colour}"
            stroke-dasharray="{filled:.1f} {gap:.1f}"
            stroke-dashoffset="0"/>
        </svg>
        <div class="ring-label">
          <span class="ring-num">{int(value)}</span>
          <span class="ring-sub">/ 100</span>
        </div>
      </div>
      <div class="score-ring-title">{label}</div>
    </div>
    """


def _card(title: str, body: str) -> str:
    """Wrap `body` HTML in a titled card container."""
    return f"""
    <div class="card">
      <div class="card-title">{title}</div>
      {body}
    </div>
    """


def _feedback_list(items: list[str], icon: str) -> str:
    """Build a vertical list of feedback rows with a leading icon."""
    if not items:
        return "<p style='opacity:.5;font-size:.84rem;'>None detected.</p>"
    rows = "".join(
        f'<div class="feedback-item">'
        f'<span class="feedback-icon">{icon}</span>'
        f'<span>{item}</span>'
        f'</div>'
        for item in items
    )
    return rows


def _dim_bars(section_scores: dict[str, float]) -> str:
    """Build the per-dimension progress bar block."""
    labels = {
        "contact_info":   "Contact Info",
        "sections":       "Sections",
        "skills":         "Skills",
        "length":         "Length",
        "readability":    "Readability",
        "quantification": "Quantification",
    }
    rows = ""
    for key, label in labels.items():
        score = section_scores.get(key, 0.0)
        rows += (
            f'<div class="dim-row">'
            f'  <span class="dim-label">{label}</span>'
            f'  <div class="dim-track"><div class="dim-fill" style="width:{score:.0f}%"></div></div>'
            f'  <span class="dim-score">{score:.0f}</span>'
            f'</div>'
        )
    return rows


def _badge_row(skills: list[str], style: str = "badge-indigo") -> str:
    """Render a list of skills as inline pill badges."""
    if not skills:
        return "<p style='opacity:.5;font-size:.84rem;'>None detected.</p>"
    return "".join(
        f'<span class="badge {style}">{s}</span>' for s in sorted(skills)
    )


def _contact_chips(parsed: dict) -> str:
    """Build contact info chips from parsed resume data."""
    chips = ""
    name  = parsed.get("name")  or "—"
    email = parsed.get("email") or "—"
    phone = parsed.get("phone") or "—"

    chips += f'<div class="contact-chip"><span class="contact-icon">👤</span>{name}</div>'
    chips += f'<div class="contact-chip"><span class="contact-icon">✉️</span>{email}</div>'
    chips += f'<div class="contact-chip"><span class="contact-icon">📞</span>{phone}</div>'
    return chips


def _score_colour(score: float) -> str:
    """Map a score to a CSS colour for the ring stroke."""
    if score >= 80:
        return "#22c55e"   # green
    elif score >= 60:
        return "#f59e0b"   # amber
    else:
        return "#ef4444"   # red



# ─────────────────────────────────────────────────────────────────────────────
# Section renderers
# ─────────────────────────────────────────────────────────────────────────────

def render_landing() -> None:
    """
    Show the upload prompt when no file has been uploaded yet.
    Displayed in the right (main) panel.
    """
    st.markdown(
        """
        <div style="
            display:flex; flex-direction:column; align-items:center;
            justify-content:center; min-height:380px; gap:1rem;
            opacity:0.6; text-align:center;">
          <div style="font-size:3.5rem;">📄</div>
          <div style="font-size:1.05rem; font-weight:600;">
            Upload your résumé to get started
          </div>
          <div style="font-size:0.85rem; max-width:340px; line-height:1.6;">
            We'll extract the text, score it across six dimensions,
            check ATS compatibility, and give you a prioritised
            action plan — instantly.
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_score_panel(result: dict) -> None:
    """
    Render the two circular score rings + grade badge in the left panel.
    """
    overall = result["overall_score"]
    ats     = result["ats_score"]
    grade   = result["grade"]

    ring_html = (
        '<div style="display:flex; justify-content:space-around; '
        'align-items:flex-start; padding: 0.5rem 0 1rem;">'
        + _score_ring(overall, "Overall",       _score_colour(overall))
        + _score_ring(ats,     "ATS Score",      _score_colour(ats))
        + f'<div class="score-ring-wrap" style="justify-content:center; gap:.45rem;">'
          f'  <div class="grade-badge">{grade}</div>'
          f'  <div class="score-ring-title">Grade</div>'
          f'</div>'
        + '</div>'
    )

    # Stat pills below the rings
    wc          = result["word_count"]
    skill_count = len(result["detected_skills"])
    miss_count  = len(result["missing_skills"])

    pills = (
        f'<div style="display:flex; flex-direction:column; gap:.45rem;">'
        f'  <div class="stat-pill"><span class="dot" style="background:#6366f1"></span>'
        f'  {wc} words</div>'
        f'  <div class="stat-pill"><span class="dot" style="background:#22c55e"></span>'
        f'  {skill_count} skills detected</div>'
        f'  <div class="stat-pill"><span class="dot" style="background:#f59e0b"></span>'
        f'  {miss_count} skills missing</div>'
        f'</div>'
    )

    st.markdown(
        _card("Resume Scores", ring_html + pills),
        unsafe_allow_html=True,
    )


def render_contact_panel(parsed: dict) -> None:
    """Render contact info chips in the left panel."""
    st.markdown(
        _card("Contact Information", _contact_chips(parsed)),
        unsafe_allow_html=True,
    )


def render_extracted_text(raw_text: str) -> None:
    """Collapsible raw-text viewer — lets users verify extraction quality."""
    with st.expander("📋 View extracted resume text", expanded=False):
        if raw_text.strip():
            st.text_area(
                label="extracted",
                value=raw_text,
                height=340,
                disabled=True,
                label_visibility="collapsed",
            )
        else:
            st.warning(
                "No text could be extracted. "
                "The PDF may be scanned or image-based. "
                "OCR support is on the roadmap."
            )


def render_dimension_breakdown(section_scores: dict) -> None:
    """Per-dimension score bars in the main panel."""
    st.markdown(
        _card("Score Breakdown by Dimension", _dim_bars(section_scores)),
        unsafe_allow_html=True,
    )


def render_skills_section(detected: list[str], missing: list[str]) -> None:
    """Two-column skills card: detected (green) vs missing (amber)."""
    col_a, col_b = st.columns(2)

    with col_a:
        st.markdown(
            _card(
                f"✅ Detected Skills  ({len(detected)})",
                _badge_row(detected, "badge-green"),
            ),
            unsafe_allow_html=True,
        )

    with col_b:
        body = (
            '<p style="font-size:.8rem;opacity:.6;margin-bottom:.7rem;">'
            'High-demand skills not found in your résumé — add them if relevant.</p>'
            + _badge_row(missing, "badge-amber")
            if missing
            else '<p style="color:#4ade80;font-size:.84rem;">All benchmark skills present 🎉</p>'
        )
        st.markdown(
            _card(f"🔎 Missing Skills  ({len(missing)})", body),
            unsafe_allow_html=True,
        )


def render_feedback_section(result: dict) -> None:
    """
    Three-column feedback grid:
      Strengths  |  Weaknesses  |  Suggestions
    """
    col_s, col_w, col_sg = st.columns(3)

    with col_s:
        st.markdown(
            _card(
                f"✅ Strengths  ({len(result['strengths'])})",
                _feedback_list(result["strengths"], "✓"),
            ),
            unsafe_allow_html=True,
        )

    with col_w:
        st.markdown(
            _card(
                f"⚠️ Weaknesses  ({len(result['weaknesses'])})",
                _feedback_list(result["weaknesses"], "✗"),
            ),
            unsafe_allow_html=True,
        )

    with col_sg:
        # Numbered suggestions so the candidate has a clear action order
        items = result.get("suggestions", [])
        if items:
            rows = "".join(
                f'<div class="feedback-item">'
                f'<span class="feedback-icon" style="color:#fbbf24;font-weight:700;">{i}.</span>'
                f'<span>{tip}</span>'
                f'</div>'
                for i, tip in enumerate(items, 1)
            )
        else:
            rows = "<p style='color:#4ade80;font-size:.84rem;'>No improvements needed 🎉</p>"

        st.markdown(
            _card(f"💡 Suggestions  ({len(items)})", rows),
            unsafe_allow_html=True,
        )


def render_ai_feedback(ai_feedback: str) -> None:
    """Full-width AI feedback narrative at the bottom of the main panel."""
    if not ai_feedback:
        return
    st.markdown(
        f'<div class="ai-box">'
        f'  <div style="font-size:.7rem;font-weight:600;letter-spacing:.08em;'
        f'text-transform:uppercase;opacity:.5;margin-bottom:.6rem;">🤖 AI Feedback</div>'
        f'  {ai_feedback}'
        f'</div>',
        unsafe_allow_html=True,
    )



# ─────────────────────────────────────────────────────────────────────────────
# Main application
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    """
    Application entry point.

    Layout
    ------
    ┌─────────────────────────────────────────────────────┐
    │  Hero header (full width)                           │
    ├──────────────────┬──────────────────────────────────┤
    │  Left panel      │  Right / main panel              │
    │  · Upload        │  · Landing prompt  OR            │
    │  · Scores        │  · Dimension breakdown            │
    │  · Contact info  │  · Skills (detected + missing)   │
    │  · Raw text      │  · Strengths / Weaknesses / Tips  │
    │                  │  · AI Feedback                   │
    └──────────────────┴──────────────────────────────────┘

    Error handling
    --------------
    - Empty upload  → st.error with guidance
    - Parse failure → st.error with scanned-PDF hint
    - Analyze exception → st.error with traceback hint (dev-mode)
    All errors are caught at this level; render functions never raise.
    """

    _inject_css()

    # ── Hero header ────────────────────────────────────────────────────
    st.markdown(
        """
        <div class="hero">
          <h1>📄 AI Resume Analyzer</h1>
          <p>
            Get an instant, data-driven review of your résumé —
            overall quality score, ATS compatibility, skill gaps,
            and prioritised improvements.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── Two-column shell ───────────────────────────────────────────────
    # Column ratio 1 : 2.4  gives the left panel a sidebar feel while
    # leaving the bulk of the viewport for the analysis content.
    left, right = st.columns([1, 2.4], gap="large")

    # ── Left panel ─────────────────────────────────────────────────────
    with left:
        # Upload widget
        st.markdown(
            '<div class="card-title" style="margin-bottom:.5rem;">Upload Résumé</div>',
            unsafe_allow_html=True,
        )
        uploaded_file = st.file_uploader(
            label="PDF only",
            type=["pdf"],
            label_visibility="collapsed",
            help="Text-based PDFs only. DOCX support is coming soon.",
        )

        # Nothing uploaded yet — show a quiet prompt and stop
        if uploaded_file is None:
            st.markdown(
                '<p style="font-size:.8rem;opacity:.45;margin-top:.4rem;">'
                'Drag & drop or click to browse</p>',
                unsafe_allow_html=True,
            )
            with right:
                render_landing()
            return

        # ── Parse ───────────────────────────────────────────────────────
        parser = get_parser()
        with st.spinner("Extracting text…"):
            try:
                parsed_data = parser.parse_pdf_upload(uploaded_file)
            except Exception as exc:
                st.error(
                    f"Unexpected error while reading the PDF: `{exc}`\n\n"
                    "Please try a different file.",
                    icon="🚨",
                )
                with right:
                    render_landing()
                return

        if not parsed_data:
            st.error(
                "Could not extract text from this PDF. "
                "It may be a scanned/image-based file. "
                "Please upload a text-based PDF.",
                icon="🚨",
            )
            with right:
                render_landing()
            return

        # ── Analyze ────────────────────────────────────────────────────
        analyzer = get_analyzer()
        with st.spinner("Analysing résumé…"):
            try:
                result = analyzer.analyze_to_dict(parsed_data)
            except Exception as exc:
                st.error(
                    f"Analysis failed unexpectedly: `{exc}`",
                    icon="🚨",
                )
                with right:
                    render_landing()
                return

        # Success confirmation
        word_count = len(parsed_data["raw_text"].split())
        st.success(
            f"**{uploaded_file.name}** — {word_count} words extracted",
            icon="✅",
        )

        # Score rings + stat pills
        render_score_panel(result)

        # Contact info
        render_contact_panel(parsed_data)

        # Raw text viewer
        render_extracted_text(parsed_data["raw_text"])

    # ── Right / main panel ─────────────────────────────────────────────
    with right:

        # Section header
        st.markdown(
            '<div style="font-size:1.15rem;font-weight:700;margin-bottom:1rem;">'
            'Analysis Results</div>',
            unsafe_allow_html=True,
        )

        # Dimension breakdown bars
        render_dimension_breakdown(result.get("section_scores", {}))

        # Skills: detected + missing
        render_skills_section(
            result.get("detected_skills", []),
            result.get("missing_skills",  []),
        )

        # Strengths / Weaknesses / Suggestions
        render_feedback_section(result)

        # AI narrative feedback
        render_ai_feedback(result.get("ai_feedback", ""))


if __name__ == "__main__":
    main()
