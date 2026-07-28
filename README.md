# AI Resume Analyzer

A Python tool that parses resumes and provides structured feedback, scoring, and improvement suggestions. Built with clean separation of concerns and designed to plug in AI/LLM capabilities at any stage.

---

## Project Structure

```
AI-Resume-Analyzer/
│
├── app.py              # Entry point — orchestrates parse → analyze → display
├── resume_parser.py    # Extracts text and structured data from resume files
├── analyzer.py         # Scores the resume and generates feedback
├── requirements.txt    # Python dependencies
├── .gitignore          # Files excluded from version control
└── README.md           # This file
```

---

## Quickstart

### 1. Clone the repo

```bash
git clone https://github.com/your-username/AI-Resume-Analyzer.git
cd AI-Resume-Analyzer
```

### 2. Create and activate a virtual environment

```bash
# Windows
python -m venv .venv
.venv\Scripts\activate

# macOS / Linux
python -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the analyzer

```bash
# Pass a resume file as an argument
python app.py path/to/resume.pdf

# Or run interactively
python app.py
```

---

## Supported File Types

| Format | Status        | Library       |
|--------|---------------|---------------|
| `.txt` | Supported     | Built-in      |
| `.pdf` | Supported     | PyMuPDF       |
| `.docx`| Planned       | python-docx   |
| Scanned PDF (image) | Planned | pytesseract |

---

## How It Works

```
┌──────────┐     ┌────────────────┐     ┌──────────────────┐
│ app.py   │────▶│ resume_parser  │────▶│ ResumeAnalyzer   │
│ (Entry)  │     │ .parse()       │     │ .analyze()       │
└──────────┘     └────────────────┘     └──────────────────┘
                        │                        │
                  Extracts:               Produces:
                  • Raw text             • Score (0–100)
                  • Name/Email/Phone     • Letter grade
                  • Skills              • Strengths
                  • Sections            • Improvements
                                        • AI feedback
```

---

## Analysis Scoring

The analyzer scores five dimensions:

| Dimension        | Weight | What it checks                         |
|------------------|--------|-----------------------------------------|
| Contact Info     | 15%    | Name, email, phone present              |
| Section Coverage | 30%    | Summary, Experience, Education, Skills  |
| Skills Breadth   | 25%    | Number of detected technical skills     |
| Resume Length    | 15%    | Word count (ideal: 300–700 words)       |
| Readability      | 15%    | Line lengths, formatting signals        |

---

## Adding AI / LLM Integration

The project is wired for AI from day one. To activate:

### OpenAI GPT (narrative feedback)

1. Add your key to a `.env` file:
   ```
   OPENAI_API_KEY=sk-...
   ```

2. Uncomment the `openai` line in `requirements.txt` and reinstall:
   ```bash
   pip install -r requirements.txt
   ```

3. In `analyzer.py`, replace the `_generate_ai_feedback` stub with the OpenAI call shown in the docstring comments.

### Semantic Job Matching

Uncomment `sentence-transformers` in `requirements.txt`. Pass a job description string to a new `match_job(resume_data, job_description)` method in `ResumeAnalyzer`.

### spaCy NER (name/skill extraction)

Uncomment `spacy` in `requirements.txt`, download a model, and replace the regex helpers in `resume_parser.py` with NER-based extractors.

---

## Environment Variables

Create a `.env` file in the project root (never commit this file):

```env
# AI Provider Keys
OPENAI_API_KEY=your_key_here

# Future integrations
# ANTHROPIC_API_KEY=your_key_here
# COHERE_API_KEY=your_key_here
```

Load them in code with:

```python
from dotenv import load_dotenv
import os

load_dotenv()
api_key = os.getenv("OPENAI_API_KEY")
```

---

## Roadmap

- [x] PDF and TXT parsing
- [x] Rule-based scoring engine
- [x] Contact info and section extraction
- [x] Skill keyword detection
- [ ] DOCX support
- [ ] OpenAI GPT feedback integration
- [ ] Semantic job description matching
- [ ] spaCy NER for smarter extraction
- [ ] FastAPI REST endpoint
- [ ] Web UI (React or Streamlit)
- [ ] Batch processing mode
- [ ] Export results to PDF/JSON

---

## License

MIT
