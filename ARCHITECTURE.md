# System Architecture

## Two Separate Communication Paths

### Path 1: Teacher Q&A System (Teacher → Students)
**Purpose**: Teacher broadcasts questions to all students and collects answers

**Flow**:
1. Teacher creates question (MCQ or short answer)
2. Question broadcast to all students via WebSocket
3. Students submit answers
4. Teacher views live results (aggregated for MCQ, individual for short answer)
5. Teacher closes question

**Database Tables**:
- `questions` - Teacher-created questions
- `answers` - Student responses to teacher questions

**Endpoints**:
- `POST /v1/classes/{id}/questions` - Teacher broadcasts question
- `POST /v1/questions/{id}/answers` - Student submits answer
- `POST /v1/questions/{id}/close` - Teacher closes question
- `GET /v1/questions/{id}/results` - Get question results

**Console Commands**:
- `list` - List all teacher questions
- `cquestions CLASS_ID` - List teacher questions for a class
- `view QUESTION_ID` - View question and all answers

---

### Path 2: Student Questions (Students → Teacher)
**Purpose**: Students can ask questions to teacher anytime during class

**Flow**:
1. Student types question in "Ask Teacher a Question" section
2. Question sent to teacher in real-time via WebSocket
3. Teacher sees question appear in "Student Questions" list
4. Questions ordered by arrival time (chronological)
5. Teacher can mark as answered/dismissed (optional)

**Database Tables**:
- `student_questions` - Questions asked BY students TO teacher

**Endpoints**:
- `POST /v1/classes/{id}/student-questions` - Student asks question
- `GET /v1/classes/{id}/student-questions` - Teacher views all student questions
- `PATCH /v1/student-questions/{id}/status` - Update question status

**Console Commands**:
- `squestions CLASS_ID` - List student questions for a class

**WebSocket Events**:
- `student:question` - Broadcasts when new student question arrives

---

## Key Differences

| Feature | Teacher Q&A (Path 1) | Student Questions (Path 2) |
|---------|---------------------|---------------------------|
| Direction | Teacher → Students | Students → Teacher |
| Purpose | Assess understanding | Ask for clarification |
| Timing | Teacher-initiated | Student-initiated anytime |
| Display | Results aggregated/individual | List of incoming questions |
| Status | Active/Closed | Pending/Answered/Dismissed |
| Database | `questions` + `answers` | `student_questions` |

---

## AI Integration

Both paths support optional AI processing:

**Teacher Q&A (Path 1)**:
- Teacher checkbox: "Use AI to formalize and shorten question"
- Student checkbox: "Use AI to formalize and translate answer" (short answer only)
- Context-aware: Answer processing considers the question text
- Example: "10" → "10 o'clock" when question is "What time is it?"

**Student Questions (Path 2)**:
- Student checkbox: "Use AI to formalize and improve question"
- AI improves clarity and grammar of student questions
- Example: "can u explain hw" → "Could you please explain the homework assignment?"
- Enabled by default, can be toggled off

**AI Behavior**:
- All AI features default to enabled (`use_ai: true`)
- Graceful fallback: If OpenAI API fails, original text is used
- Only short answers in Path 1 get AI processing (MCQ choices unchanged)

---

## Console Tool

The console provides inspection capabilities for both paths:

```bash
python console.py

# Path 1: Teacher Q&A
(qa) list                       # All teacher questions
(qa) cquestions CLASS_ID        # Teacher questions for a class
(qa) view QUESTION_ID           # Question details + all answers
(qa) search QUESTION_ID student NAME  # Filter answers

# Path 2: Student Questions
(qa) squestions CLASS_ID        # Student questions for a class

# General
(qa) classes                    # All classes
(qa) cstudents CLASS_ID         # Students in a class
```

---

## WebSocket Events

| Event | Path | Direction | Payload |
|-------|------|-----------|---------|
| `question:new` | Path 1 | Teacher → Students | Question object |
| `results:update` | Path 1 | Server → Teacher | MCQ counts |
| `question:closed` | Path 1 | Teacher → Students | Question ID |
| `student:question` | Path 2 | Students → Teacher | Question object |
