# ClassPulse

AI-enabled classroom assessment platform built for **CSE 327**. Teachers upload lecture slides (PDF/PPTX), automatically extract key concepts, generate and validate quiz sets, review/publish quizzes, and track class mastery with AI-generated insights.

## Tech Stack
- **Frontend:** Next.js (TypeScript, Tailwind CSS, Recharts)
- **Backend:** FastAPI (Python, Pydantic)
- **Database & Auth:** Supabase (PostgreSQL, Row-Level Security, Auth)
- **AI Pipeline:** Groq (OpenAI-compatible API)

## Core Features
1. **Role-Based Auth & Courses:** Separate Teacher and Student workflows with Supabase Auth.
2. **Slide Parsing & Concept Extraction:** Parses PDF/PPTX decks and extracts structured concepts + prerequisites.
3. **Quiz Generation & Validation:** Generates misconception-aware MCQs and short-answer questions with rubrics, validated in a second AI pass before saving as drafts.
4. **Teacher Quiz Review:** Edit prompts/options/rubrics, delete questions, and publish/unpublish quizzes.
5. **Secure Quiz Delivery & AI Grading:** Strips answer keys/rubrics for students, grades MCQs instantly, and grades short answers via AI with confidence flagging (`< 0.7` flagged for teacher review).
6. **Mastery Dashboard & AI Insights:** Recharts concept mastery bar chart paired with an AI-generated lecture insight summary.

## Local Development

### Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
