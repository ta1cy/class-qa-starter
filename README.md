# Class Q&A – Minimal Starter

A tiny end‑to‑end prototype for live classroom questions (teacher) and answers (students), with realtime fan‑out.

## What’s included
- **FastAPI** server with REST + WebSocket rooms per class
- **In‑memory** stores (swap for Postgres/Redis later)
- **Teacher** and **Student** minimal web pages (no build step)

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install fastapi uvicorn "python-multipart"
python server.py
# Open in browser:
#  Teacher: http://127.0.0.1:8000/static/teacher.html
#  Student: http://127.0.0.1:8000/static/student.html
```

## Demo flow
1) Teacher creates a class → copy **Class ID**.
2) Student opens Student page → join with **Class ID** + name.
3) Teacher sends MCQ/Short question → students answer.
4) Teacher sees live results for MCQ; close when done.

## API (MVP)
- `POST /v1/classes` → `{name, teacher_name}` → `{class_id, join_code, teacher_id}`
- `POST /v1/classes/{class_id}/join` → `{name, student_id}` → `{user_id}`
- `POST /v1/classes/{class_id}/questions` (header: `X-User-Id: teacher_id`) → `{type, text, choices?}`
- `POST /v1/questions/{q_id}/answers` → `{user_id, payload}`
- `POST /v1/questions/{q_id}/close` (header: `X-User-Id`) → closes question
- `GET  /v1/questions/{q_id}/results` → aggregate

## Notes & next steps
- This is **not** production: no DB, no auth beyond a header for teacher actions, and no rate limiting.
- Next steps: Postgres schema, Redis pub/sub, proper auth (OIDC or magic‑link), grading rules, CSV export.
