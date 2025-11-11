# Class Q&A – Minimal Starter

A tiny end‑to‑end prototype for live classroom questions (teacher) and answers (students), with realtime fan‑out.

## Features
- **Two Communication Paths**:
  - **Path 1**: Teacher Q&A (Teacher → Students) - Teacher broadcasts questions, students answer
  - **Path 2**: Student Questions (Students → Teacher) - Students ask questions anytime, teacher views them
- **AI Integration**: Optional ChatGPT-powered formalization for questions and context-aware answer processing
- **Real-time Updates**: WebSocket-based live updates for both communication paths
- **Database**: SQLite with SQLAlchemy ORM
- **Testing**: Comprehensive pytest test suite with 41+ tests

## What's included
- **FastAPI** server with REST + WebSocket rooms per class
- **SQLite** database with SQLAlchemy ORM (swap for Postgres later)
- **ChatGPT Integration** for question/answer formalization (optional, toggleable)
- **Teacher** and **Student** minimal web pages (no build step)
- **Console** CLI tool for inspecting classes and questions
- **Comprehensive test suite** covering both communication paths and AI features

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Optional: Set up OpenAI API key for AI features
echo "OPENAI_API_KEY=your-key-here" > .env

python server.py
# Open in browser:
#  Teacher: http://127.0.0.1:8000/static/teacher.html
#  Student: http://127.0.0.1:8000/static/student.html
```

## Testing
Run the comprehensive test suite:
```bash
# Run all tests
pytest tests/ -v

# Run specific test files
pytest tests/test_path1_teacher_qa.py -v          # Teacher Q&A tests
pytest tests/test_path2_student_questions.py -v   # Student questions tests
pytest tests/test_ai_integration.py -v            # AI integration tests

# Run with coverage
pytest tests/ --cov=. --cov-report=html
```

Test coverage:
- **41 tests** covering all major features
- Path 1 (Teacher Q&A): class operations, MCQ flow, short answer flow, question lifecycle
- Path 2 (Student Questions): submission, viewing, status updates, separation from Path 1
- AI Integration: formalization with/without AI, context-awareness, error fallback

## Demo flow
### Path 1: Teacher Q&A
1) Teacher creates a class → copy **Class ID**.
2) Student opens Student page → join with **Class ID** + name.
3) Teacher sends MCQ/Short question (with optional AI formalization) → students answer.
4) Students submit answers (with optional AI processing for short answers).
5) Teacher sees live results for MCQ; close when done.

### Path 2: Student Questions
1) After joining a class, students can ask questions anytime using the "Ask Teacher a Question" card.
2) Teacher sees incoming questions in real-time in the "Student Questions" section.
3) Teacher can mark questions as answered or dismissed.

## Console Commands
```bash
python console.py

# Available commands:
classes               # List all classes
class CLASS_ID        # Show class details
students CLASS_ID     # List students in class
questions CLASS_ID    # List teacher questions (Path 1)
squestions CLASS_ID   # List student questions (Path 2)
answers QUESTION_ID   # Show answers for a question
help                  # Show help
quit                  # Exit
```

## API (MVP)
### Path 1: Teacher Q&A (Teacher → Students)
- `POST /v1/classes` → `{name, teacher_name}` → `{class_id, join_code, teacher_id}`
- `POST /v1/classes/{class_id}/join` → `{name, student_id}` → `{user_id}`
- `POST /v1/classes/{class_id}/questions` (header: `X-User-Id: teacher_id`) → `{type, text, choices?, use_ai?}`
- `POST /v1/questions/{q_id}/answers` → `{user_id, payload, use_ai?}`
- `POST /v1/questions/{q_id}/close` (header: `X-User-Id`) → closes question
- `GET  /v1/questions/{q_id}/results` → aggregate

### Path 2: Student Questions (Students → Teacher)
- `POST /v1/classes/{class_id}/student-questions` → `{user_id, text}` → `{ok, question_id}`
- `GET /v1/classes/{class_id}/student-questions` → list of student questions with status
- `PATCH /v1/student-questions/{sq_id}/status` → `{status}` → update question status

### Other Endpoints
- `GET /v1/questions` → list all questions
- `GET /v1/classes` → list all classes
- `GET /v1/classes/{class_id}` → class details
- `GET /v1/classes/{class_id}/students` → students in class
- `GET /v1/classes/{class_id}/questions` → questions in class

## Architecture
See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed documentation on the two-path communication system.

## Notes & next steps
- This is **not** production: SQLite DB, basic auth via headers, and no rate limiting.
- **AI fallback**: When OpenAI API fails, original text is used automatically
- Next steps: Postgres migration, Redis pub/sub, proper auth (OIDC or magic‑link), grading rules, CSV export.
