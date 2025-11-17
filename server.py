# FastAPI classroom Q&A (minimal starter)
# Run: 1) pip install fastapi uvicorn "python-multipart"  2) python server.py
# Open: http://127.0.0.1:8000/static/teacher.html  and  http://127.0.0.1:8000/static/student.html

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, Depends
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, validator
import uuid
from typing import Dict, List, Any, DefaultDict, cast
from collections import defaultdict
from sqlalchemy.orm import Session
from sqlalchemy import func
import subprocess
import os
import signal
import time
import getpass
from openai import OpenAI
from dotenv import load_dotenv
from fastapi import UploadFile, File, Form
import tempfile
import json

# Load environment variables from .env file
load_dotenv()

app = FastAPI(title="Class Q&A Starter")

# OpenAI Configuration - set OPENAI_API_KEY environment variable or in .env file
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
openai_client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

# Audio storage directory
AUDIO_STORAGE_DIR = "audio_storage"
os.makedirs(AUDIO_STORAGE_DIR, exist_ok=True)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static client files
app.mount("/static", StaticFiles(directory="static"), name="static")

# ----------------- Database setup -----------------
from database import get_db, User, Class, Enrollment, Question, Answer, StudentQuestion
import json


# active WebSocket connections per class
ws_rooms: DefaultDict[str, List[WebSocket]] = defaultdict(list)

# ----------------- Models -----------------
class CreateClassIn(BaseModel):
    name: str
    teacher_name: str

class JoinClassIn(BaseModel):
    name: str = Field(..., min_length=1, description="Student display name (required, non-blank)")
    student_id: str = Field("", description="Optional external/student number")

    @validator("name")
    def name_not_blank(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("name cannot be blank")
        return v.strip()

class CreateQuestionIn(BaseModel):
    type: str  # "mcq" | "short"
    text: str
    choices: List[str] = []  # if mcq
    use_ai: bool = True  # whether to use AI formalization

class SubmitAnswerIn(BaseModel):
    user_id: str
    payload: Any
    use_ai: bool = True  # whether to use AI processing

class AskQuestionIn(BaseModel):
    user_id: str
    text: str
    use_ai: bool = True

# ----------------- Helpers -----------------
def broadcast(class_id: str, event: str, data: Any):
    dead = []
    for ws in ws_rooms[class_id]:
        try:
            import json as _json
            msg = _json.dumps({"event": event, "data": data})
            # send_text is awaitable; but we're in sync context -> schedule via background?
            # For simplicity, we use a quick workaround: spawn tasks via loop. Keep it simple for MVP with try/except.
            # In FastAPI, we must await - so we collect coroutines and run later.
        except RuntimeError:
            pass
    # NOTE: actual broadcast is done in async version below

import asyncio, json

async def broadcast_async(class_id: str, event: str, data: Any):
    msg = json.dumps({"event": event, "data": data})
    alive = []
    for ws in ws_rooms[class_id]:
        try:
            await ws.send_text(msg)
            alive.append(ws)
        except Exception:
            # drop broken connection
            pass
    ws_rooms[class_id] = alive

# Note: This function is no longer used as we've moved to a database model
# Use get_results endpoint instead for MCQ aggregation

# ----------------- Server-side activity logging -----------------
def _preview(text: Any, max_len: int = 120) -> str:
    try:
        s = str(text)
    except Exception:
        s = "<unprintable>"
    if len(s) > max_len:
        return s[: max_len - 1] + "…"
    return s

def log_event(kind: str, msg: str):
    ts = time.strftime("%H:%M:%S")
    print(f"[{ts}] {kind}: {msg}")

async def formalize_question_with_chatgpt(original_text: str) -> str:
    """
    Send question to ChatGPT to formalize, translate to English, and shorten it.
    Returns the formatted question, or original if ChatGPT unavailable.
    """
    if not openai_client:
        log_event("CHATGPT:SKIP", "OpenAI API key not configured, using original question")
        return original_text
    
    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": "You are a helpful assistant that translates to English, formalizes and shortens classroom questions. If the question is not in English, translate it first. Then make the question clear, concise, and grammatically correct while preserving the original meaning. Keep it under 100 words. Output only the final English question."
                },
                {
                    "role": "user",
                    "content": f"Translate to English (if needed), formalize and shorten this classroom question:\n\n{original_text}"
                }
            ],
            temperature=0.7,
            max_tokens=200
        )
        
        formatted = response.choices[0].message.content
        if not formatted:
            return original_text
        formatted = formatted.strip()
        log_event("CHATGPT:FORMAT", f"Original: '{_preview(original_text, 60)}' → Formatted: '{_preview(formatted, 60)}'")
        return formatted
    except Exception as e:
        log_event("CHATGPT:ERROR", f"Failed to format question: {e}")
        return original_text

async def formalize_answer_with_chatgpt(original_text: str, question_text: str) -> str:
    """
    Send student answer to ChatGPT to formalize and translate to English.
    Considers the question context to properly interpret the answer.
    Returns the formatted answer in English, or original if ChatGPT unavailable.
    """
    if not openai_client:
        return original_text
    
    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": "You are a helpful assistant that formalizes student answers and translates them to English. Consider the question context to properly interpret the answer. If the answer is already in English, just make it grammatically correct and clear. If it's in another language, translate it to English while preserving the meaning. Keep the answer concise. Output ONLY the formalized answer without any prefixes or explanations."
                },
                {
                    "role": "user",
                    "content": f"Question: {question_text}\n\nStudent's answer: {original_text}\n\nFormalize and translate the answer to English if needed, considering the question context:"
                }
            ],
            temperature=0.5,
            max_tokens=150
        )
        
        formatted = response.choices[0].message.content
        if not formatted:
            return original_text
        formatted = formatted.strip()
        
        # Remove common AI prefixes
        prefixes_to_remove = [
            "The student's response can be formalized as: ",
            "The student's answer can be formalized as: ",
            "Formalized answer: ",
            "Answer: ",
        ]
        for prefix in prefixes_to_remove:
            if formatted.startswith(prefix):
                formatted = formatted[len(prefix):].strip()
                break
        
        if formatted != original_text:
            log_event("CHATGPT:ANSWER", f"'{_preview(original_text, 40)}' → '{_preview(formatted, 40)}'")
        return formatted
    except Exception as e:
        log_event("CHATGPT:ERROR", f"Failed to format answer: {e}")
        return original_text

async def transcribe_audio_with_whisper(audio_file_path: str) -> str:
    """
    Transcribe audio file using OpenAI Whisper API.
    Returns the transcribed text, or error message if unavailable.
    """
    if not openai_client:
        log_event("WHISPER:SKIP", "OpenAI API key not configured")
        return "[Audio transcription unavailable - OpenAI API key not configured]"
    
    try:
        with open(audio_file_path, "rb") as audio_file:
            transcript = openai_client.audio.transcriptions.create(
                model="whisper-1",
                file=audio_file,
                language="en"  # Force English transcription
            )
        
        transcribed_text = transcript.text
        log_event("WHISPER:TRANSCRIBE", f"Transcribed: '{_preview(transcribed_text, 100)}'")
        return transcribed_text
    except Exception as e:
        log_event("WHISPER:ERROR", f"Failed to transcribe audio: {e}")
        return f"[Audio transcription failed: {str(e)}]"

@app.post("/v1/classes")
async def create_class(body: CreateClassIn, db: Session = Depends(get_db)):
    teacher_id = str(uuid.uuid4())
    
    # Create teacher user
    user = User(
        id=teacher_id,
        name=body.teacher_name,
        role="teacher"
    )
    db.add(user)
    
    # Create class
    class_id = str(uuid.uuid4())[:8]
    join_code = class_id[-6:]  # simple join code
    class_ = Class(
        id=class_id,
        name=body.name,
        teacher_id=teacher_id,
        join_code=join_code
    )
    db.add(class_)
    
    # Create enrollment
    enrollment = Enrollment(
        class_id=class_id,
        user_id=teacher_id
    )
    db.add(enrollment)
    
    db.commit()
    log_event(
        "CLASS:CREATE",
        f"Teacher '{body.teacher_name}' ({teacher_id}) created class '{body.name}' (class_id={class_id}, join={join_code})",
    )
    return {"class_id": class_id, "join_code": join_code, "teacher_id": teacher_id}
@app.post("/v1/classes/{class_id}/join")
async def join_class(class_id: str, body: JoinClassIn, db: Session = Depends(get_db)):
    # Check if class exists by ID or join code
    class_ = db.query(Class).filter(
        (Class.id == class_id) | (Class.join_code == class_id)
    ).first()
    if not class_:
        return JSONResponse({"error": "class not found"}, status_code=404)
    # Validate class_id presence
    if not class_id or not class_id.strip():
        return JSONResponse({"error": "class_id is required"}, status_code=400)
    
    # Use the actual class ID from the database
    actual_class_id = class_.id
    
    # Create student user
    user_id = str(uuid.uuid4())
    user = User(
        id=user_id,
        name=body.name,
        role="student",
        student_id=body.student_id
    )
    db.add(user)
    
    # Create enrollment
    enrollment = Enrollment(
        class_id=actual_class_id,
        user_id=user_id
    )
    db.add(enrollment)
    
    db.commit()
    # Build a friendly log line: always show student name; only include student_id if provided
    display_name = (body.name or "").strip() or "Anonymous"
    sid = (body.student_id or "").strip()
    if sid:
        msg = f"Student '{display_name}' ({user_id}) joined class_id={class_id} (student_id={sid})"
    else:
        msg = f"Student '{display_name}' ({user_id}) joined class_id={class_id}"
    log_event("CLASS:JOIN", msg)
    
    # Broadcast student joined event
    student_count = (
        db.query(Enrollment)
        .join(User, Enrollment.user_id == User.id)
        .filter(Enrollment.class_id == actual_class_id, User.role == "student")
        .count()
    )
    log_event("STUDENT:COUNT", f"Broadcasting student joined. Class {actual_class_id} now has {student_count} students")
    await broadcast_async(actual_class_id, "student:joined", {"student_count": student_count, "student_name": display_name})
    
    return {"user_id": user_id, "class_id": actual_class_id}

@app.post("/v1/classes/{class_id}/leave")
async def leave_class(class_id: str, request: Request, db: Session = Depends(get_db)):
    # Check if class exists by ID or join code
    class_ = db.query(Class).filter(
        (Class.id == class_id) | (Class.join_code == class_id)
    ).first()
    if not class_:
        return JSONResponse({"error": "class not found"}, status_code=404)
    
    # Use the actual class ID from the database
    actual_class_id = class_.id
    
    # Get user_id from header
    user_id = request.headers.get("x-user-id", "")
    if not user_id:
        return JSONResponse({"error": "user_id required in X-User-Id header"}, status_code=400)
    
    # Find and delete the enrollment
    enrollment = db.query(Enrollment).filter(
        Enrollment.class_id == actual_class_id,
        Enrollment.user_id == user_id
    ).first()
    
    if not enrollment:
        return JSONResponse({"error": "enrollment not found"}, status_code=404)
    
    # Get user name for logging
    user = db.query(User).filter(User.id == user_id).first()
    user_name = user.name if user else "Unknown"
    
    # Delete enrollment
    db.delete(enrollment)
    db.commit()
    
    # Get updated student count
    student_count = (
        db.query(Enrollment)
        .join(User, Enrollment.user_id == User.id)
        .filter(Enrollment.class_id == actual_class_id, User.role == "student")
        .count()
    )
    
    log_event("CLASS:LEAVE", f"Student '{user_name}' ({user_id}) left class_id={actual_class_id}")
    log_event("STUDENT:COUNT", f"Broadcasting student left. Class {actual_class_id} now has {student_count} students")
    
    # Broadcast updated student count
    await broadcast_async(actual_class_id, "student:left", {"student_count": student_count, "student_name": user_name})
    
    return {"ok": True, "message": "Left class successfully", "student_count": student_count}

@app.post("/v1/classes/{class_id}/questions")
async def create_question(class_id: str, body: CreateQuestionIn, request: Request, db: Session = Depends(get_db)):
    # Check if class exists
    class_ = db.query(Class).filter(Class.id == class_id).first()
    if not class_:
        return JSONResponse({"error": "class not found"}, status_code=404)
    
    # Treat request header X-User-Id as teacher (MVP auth)
    teacher_id = request.headers.get("x-user-id", "")
    teacher = db.query(User).filter(User.id == teacher_id, User.role == "teacher").first()
    if not teacher:
        return JSONResponse({"error": "teacher auth required via X-User-Id"}, status_code=401)
    
    # Formalize and shorten question text using ChatGPT if enabled
    original_text = body.text
    formatted_text = original_text
    if body.use_ai:
        try:
            formatted_text = await formalize_question_with_chatgpt(original_text)
        except Exception as e:
            # Fallback to original text if AI fails
            log_event("AI:ERROR", f"Question formalization failed: {e}, using original text")
            formatted_text = original_text
    
    q_id = str(uuid.uuid4())[:8]
    question = Question(
        id=q_id,
        class_id=class_id,
        teacher_id=teacher_id,
        type=body.type,
        text=formatted_text,  # Use formatted text
        choices=json.dumps(body.choices) if body.choices else None,
        is_active=True,
        created_at=time.time()
    )
    db.add(question)
    db.commit()
    db.refresh(question)
    
    # Prepare response data
    q = {
        "id": question.id,
        "class_id": question.class_id,
        "teacher_id": question.teacher_id,
        "type": question.type,
        "text": question.text,
        "choices": json.loads(cast(str, question.choices)) if question.choices is not None else [],
        "is_active": question.is_active,
        "created_at": question.created_at
    }
    
    # notify room
    await broadcast_async(class_id, "question:new", q)
    log_event(
        "QUESTION:SEND",
        f"Teacher '{teacher.name}' ({teacher_id}) asked [{body.type}] in class {class_id} q_id={q_id}: '{_preview(formatted_text)}'",
    )
    return q

@app.post("/v1/classes/{class_id}/questions/voice")
async def create_question_from_voice(
    class_id: str,
    request: Request,
    audio: UploadFile = File(...),
    type: str = Form(...),
    use_ai: bool = Form(True),
    choices: str = Form(None),
    db: Session = Depends(get_db)
):
    """
    Create a question from voice audio.
    1. Save original audio file
    2. Transcribe audio to text using Whisper
    3. Optionally formalize with ChatGPT
    4. Create question and broadcast to students
    """
    # Check if class exists
    class_ = db.query(Class).filter(Class.id == class_id).first()
    if not class_:
        return JSONResponse({"error": "class not found"}, status_code=404)
    
    # Treat request header X-User-Id as teacher
    teacher_id = request.headers.get("x-user-id", "")
    teacher = db.query(User).filter(User.id == teacher_id, User.role == "teacher").first()
    if not teacher:
        return JSONResponse({"error": "teacher auth required via X-User-Id"}, status_code=401)
    
    # Generate unique question ID
    q_id = str(uuid.uuid4())[:8]
    
    # Save audio to permanent storage
    audio_filename = f"question_{q_id}_{int(time.time())}.webm"
    audio_path = os.path.join(AUDIO_STORAGE_DIR, audio_filename)
    temp_audio_path = None
    
    try:
        # Read audio content
        content = await audio.read()
        
        # Save to permanent storage
        with open(audio_path, "wb") as f:
            f.write(content)
        
        # Create temporary file for transcription
        with tempfile.NamedTemporaryFile(delete=False, suffix=".webm") as temp_audio:
            temp_audio_path = temp_audio.name
            temp_audio.write(content)
        
        # Transcribe audio to text
        transcribed_text = await transcribe_audio_with_whisper(temp_audio_path)
        
        # Check if transcription failed
        if transcribed_text.startswith("[Audio transcription"):
            # Delete saved audio if transcription fails
            if os.path.exists(audio_path):
                os.unlink(audio_path)
            return JSONResponse({"error": transcribed_text}, status_code=500)
        
        # Formalize text if AI is enabled
        formatted_text = transcribed_text
        if use_ai:
            try:
                formatted_text = await formalize_question_with_chatgpt(transcribed_text)
            except Exception as e:
                log_event("AI:ERROR", f"Question formalization failed: {e}, using transcribed text")
                formatted_text = transcribed_text
        
        # Parse choices if provided
        choices_list = []
        if choices:
            try:
                choices_list = json.loads(choices)
            except:
                choices_list = [c.strip() for c in choices.split(",") if c.strip()]
        
        # Create question with audio path
        question = Question(
            id=q_id,
            class_id=class_id,
            teacher_id=teacher_id,
            type=type,
            text=formatted_text,
            choices=json.dumps(choices_list) if choices_list else None,
            is_active=True,
            created_at=time.time(),
            audio_path=audio_path  # Store audio file path
        )
        db.add(question)
        db.commit()
        db.refresh(question)
        
        # Prepare response data
        q = {
            "id": question.id,
            "class_id": question.class_id,
            "teacher_id": question.teacher_id,
            "type": question.type,
            "text": question.text,
            "choices": json.loads(cast(str, question.choices)) if question.choices is not None else [],
            "is_active": question.is_active,
            "created_at": question.created_at,
            "audio_path": question.audio_path
        }
        
        # Broadcast to room
        await broadcast_async(class_id, "question:new", q)
        log_event(
            "QUESTION:VOICE",
            f"Teacher '{teacher.name}' ({teacher_id}) asked [{type}] via voice in class {class_id} q_id={q_id}: '{_preview(formatted_text)}' (audio saved: {audio_filename})",
        )
        return q
        
    finally:
        # Clean up temporary file (keep permanent file)
        if temp_audio_path and os.path.exists(temp_audio_path):
            try:
                os.unlink(temp_audio_path)
            except:
                pass

@app.post("/v1/questions/{q_id}/answers")
async def submit_answer(q_id: str, body: SubmitAnswerIn, db: Session = Depends(get_db)):
    question = db.query(Question).filter(Question.id == q_id).first()
    if not question:
        return JSONResponse({"error": "question not found"}, status_code=404)
    if question.is_active is False:
        return JSONResponse({"error": "question closed"}, status_code=400)
    
    # Formalize and translate answer for short answer questions if AI enabled
    original_answer = str(body.payload)
    formatted_answer = original_answer
    
    if body.use_ai and question.type.lower() == "short":
        try:
            formatted_answer = await formalize_answer_with_chatgpt(original_answer, str(question.text))
        except Exception as e:
            # Fallback to original answer if AI fails
            log_event("AI:ERROR", f"Answer formalization failed: {e}, using original answer")
            formatted_answer = original_answer
    
    answer = Answer(
        question_id=q_id,
        user_id=body.user_id,
        payload=formatted_answer,  # Use formatted answer
        answered_at=time.time()
    )
    db.add(answer)
    db.commit()
    
    # push partial aggregate for mcq
    if question.type.lower() == "mcq":
        answers = db.query(Answer).filter(Answer.question_id == q_id).all()
        counts = {}
        choices = json.loads(cast(str, question.choices)) if question.choices is not None else []
        for choice in choices:
            counts[choice] = 0
        for a in answers:
            if a.payload in counts:
                counts[a.payload] += 1
        await broadcast_async(str(question.class_id), "results:update", {"q_id": q_id, "counts": counts})
    else:
        # For short answer questions, also broadcast update to trigger real-time display
        answers = db.query(Answer).filter(Answer.question_id == q_id).all()
        await broadcast_async(str(question.class_id), "results:update", {"q_id": q_id, "counts": {"total": len(answers)}})
    # log answer (try to resolve student name if possible)
    user = db.query(User).filter(User.id == body.user_id).first()
    uname = user.name if user else body.user_id
    log_event(
        "ANSWER:SUBMIT",
        f"Student '{uname}' ({body.user_id}) answered q_id={q_id} with '{_preview(formatted_answer)}'",
    )
    
    return {
        "ok": True,
        "processed_answer": formatted_answer
    }

@app.post("/v1/questions/{q_id}/answers/voice")
async def submit_voice_answer(
    q_id: str,
    audio: UploadFile = File(...),
    user_id: str = Form(...),
    use_ai: bool = Form(True),
    db: Session = Depends(get_db)
):
    """Submit an answer via voice recording and save original audio"""
    question = db.query(Question).filter(Question.id == q_id).first()
    if not question:
        return JSONResponse({"error": "question not found"}, status_code=404)
    if question.is_active is False:
        return JSONResponse({"error": "question closed"}, status_code=400)
    
    # Generate unique answer ID for filename
    answer_id = int(time.time() * 1000)  # millisecond timestamp
    audio_filename = f"answer_{q_id}_{user_id}_{answer_id}.webm"
    audio_path = os.path.join(AUDIO_STORAGE_DIR, audio_filename)
    temp_audio_path = None
    
    try:
        # Read audio content
        content = await audio.read()
        
        # Save to permanent storage
        with open(audio_path, "wb") as f:
            f.write(content)
        
        # Create temporary file for transcription
        with tempfile.NamedTemporaryFile(delete=False, suffix=".webm") as temp_audio:
            temp_audio_path = temp_audio.name
            temp_audio.write(content)
        
        # Transcribe audio to text
        transcribed_text = await transcribe_audio_with_whisper(temp_audio_path)
        
        # Check if transcription failed
        if transcribed_text.startswith("[Audio transcription"):
            # Delete saved audio if transcription fails
            if os.path.exists(audio_path):
                os.unlink(audio_path)
            return JSONResponse({"error": transcribed_text}, status_code=500)
        
        # Formalize answer if AI enabled and it's a short answer question
        formatted_answer = transcribed_text
        if use_ai and question.type.lower() == "short":
            try:
                formatted_answer = await formalize_answer_with_chatgpt(transcribed_text, str(question.text))
            except Exception as e:
                log_event("AI:ERROR", f"Answer formalization failed: {e}, using transcribed text")
                formatted_answer = transcribed_text
        
        # Save answer with audio path
        answer = Answer(
            question_id=q_id,
            user_id=user_id,
            payload=formatted_answer,
            answered_at=time.time(),
            audio_path=audio_path  # Store audio file path
        )
        db.add(answer)
        db.commit()
        
        # Broadcast MCQ results if applicable
        if question.type.lower() == "mcq":
            answers = db.query(Answer).filter(Answer.question_id == q_id).all()
            counts = {}
            choices = json.loads(cast(str, question.choices)) if question.choices is not None else []
            for choice in choices:
                counts[choice] = 0
            for a in answers:
                if a.payload in counts:
                    counts[a.payload] += 1
            await broadcast_async(str(question.class_id), "results:update", {"q_id": q_id, "counts": counts})
        else:
            # For short answer questions, also broadcast update to trigger real-time display
            answers = db.query(Answer).filter(Answer.question_id == q_id).all()
            await broadcast_async(str(question.class_id), "results:update", {"q_id": q_id, "counts": {"total": len(answers)}})
        
        # Log answer
        user = db.query(User).filter(User.id == user_id).first()
        uname = user.name if user else user_id
        log_event(
            "ANSWER:VOICE",
            f"Student '{uname}' ({user_id}) answered q_id={q_id} via voice with '{_preview(formatted_answer)}' (audio saved: {audio_filename})",
        )
        
        return {
            "ok": True,
            "processed_answer": formatted_answer,
            "audio_path": audio_path
        }
        
    finally:
        # Clean up temporary file (keep permanent file)
        if temp_audio_path and os.path.exists(temp_audio_path):
            try:
                os.unlink(temp_audio_path)
            except:
                pass

@app.post("/v1/questions/{q_id}/close")
async def close_question(q_id: str, request: Request, db: Session = Depends(get_db)):
    question = db.query(Question).filter(Question.id == q_id).first()
    if not question:
        return JSONResponse({"error": "question not found"}, status_code=404)
    
    # auth check
    teacher_id = request.headers.get("x-user-id", "")
    if teacher_id != question.teacher_id:
        return JSONResponse({"error": "only teacher can close"}, status_code=401)
    
    db.query(Question).filter(Question.id == q_id).update({"is_active": False})
    db.commit()
    
    await broadcast_async(str(question.class_id), "question:closed", {"q_id": q_id})
    # try to resolve teacher name for logs
    teacher = db.query(User).filter(User.id == teacher_id).first()
    tname = teacher.name if teacher else teacher_id
    log_event("QUESTION:CLOSE", f"Teacher '{tname}' ({teacher_id}) closed q_id={q_id} in class {question.class_id}")
    return {"ok": True}

@app.post("/v1/classes/{class_id}/student-questions")
async def ask_question(class_id: str, body: AskQuestionIn, db: Session = Depends(get_db)):
    """Student asks a question to the teacher"""
    # Verify class exists
    class_ = db.query(Class).filter(Class.id == class_id).first()
    if not class_:
        return JSONResponse({"error": "class not found"}, status_code=404)
    
    # Formalize question text using ChatGPT if enabled
    original_text = body.text
    formatted_text = original_text
    if body.use_ai:
        try:
            formatted_text = await formalize_question_with_chatgpt(original_text)
        except Exception as e:
            # Fallback to original text if AI fails
            log_event("AI:ERROR", f"Student question formalization failed: {e}, using original text")
            formatted_text = original_text
    
    # Create student question with formatted text
    sq = StudentQuestion(
        class_id=class_id,
        user_id=body.user_id,
        text=formatted_text,
        status="pending",
        created_at=time.time()
    )
    db.add(sq)
    db.commit()
    db.refresh(sq)
    
    # Get student info for broadcast
    user = db.query(User).filter(User.id == body.user_id).first()
    user_name = user.name if user else "Anonymous"
    
    # Broadcast to teacher in real-time
    await broadcast_async(class_id, "student:question", {
        "id": sq.id,
        "user_id": body.user_id,
        "user_name": user_name,
        "text": sq.text,
        "status": sq.status,
        "created_at": sq.created_at
    })
    
    log_event("STUDENT:QUESTION", f"Student '{user_name}' ({body.user_id}) asked in class {class_id}: '{_preview(body.text)}'")
    return {
        "ok": True,
        "question_id": sq.id,
        "processed_question": formatted_text
    }

@app.post("/v1/classes/{class_id}/student-questions/voice")
async def ask_question_voice(
    class_id: str,
    audio: UploadFile = File(...),
    user_id: str = Form(...),
    use_ai: bool = Form(True),
    db: Session = Depends(get_db)
):
    """Student asks a question to the teacher via voice and saves original audio"""
    # Verify class exists
    class_ = db.query(Class).filter(Class.id == class_id).first()
    if not class_:
        return JSONResponse({"error": "class not found"}, status_code=404)
    
    # Generate unique filename for audio
    sq_id_temp = int(time.time() * 1000)  # millisecond timestamp
    audio_filename = f"student_question_{class_id}_{user_id}_{sq_id_temp}.webm"
    audio_path = os.path.join(AUDIO_STORAGE_DIR, audio_filename)
    temp_audio_path = None
    
    try:
        # Read audio content
        content = await audio.read()
        
        # Save to permanent storage
        with open(audio_path, "wb") as f:
            f.write(content)
        
        # Create temporary file for transcription
        with tempfile.NamedTemporaryFile(delete=False, suffix=".webm") as temp_audio:
            temp_audio_path = temp_audio.name
            temp_audio.write(content)
        
        # Transcribe audio to text
        transcribed_text = await transcribe_audio_with_whisper(temp_audio_path)
        
        # Check if transcription failed
        if transcribed_text.startswith("[Audio transcription"):
            # Delete saved audio if transcription fails
            if os.path.exists(audio_path):
                os.unlink(audio_path)
            return JSONResponse({"error": transcribed_text}, status_code=500)
        
        # Formalize question text if AI enabled
        formatted_text = transcribed_text
        if use_ai:
            try:
                formatted_text = await formalize_question_with_chatgpt(transcribed_text)
            except Exception as e:
                log_event("AI:ERROR", f"Student voice question formalization failed: {e}, using transcribed text")
                formatted_text = transcribed_text
        
        # Create student question with audio path
        sq = StudentQuestion(
            class_id=class_id,
            user_id=user_id,
            text=formatted_text,
            status="pending",
            created_at=time.time(),
            audio_path=audio_path  # Store audio file path
        )
        db.add(sq)
        db.commit()
        db.refresh(sq)
        
        # Get student info for broadcast
        user = db.query(User).filter(User.id == user_id).first()
        user_name = user.name if user else "Anonymous"
        
        # Broadcast to teacher in real-time
        await broadcast_async(class_id, "student:question", {
            "id": sq.id,
            "user_id": user_id,
            "user_name": user_name,
            "text": sq.text,
            "status": sq.status,
            "created_at": sq.created_at,
            "audio_path": sq.audio_path
        })
        
        log_event("STUDENT:VOICE_QUESTION", f"Student '{user_name}' ({user_id}) asked via voice in class {class_id}: '{_preview(formatted_text)}' (audio saved: {audio_filename})")
        return {
            "ok": True,
            "question_id": sq.id,
            "processed_question": formatted_text,
            "audio_path": audio_path
        }
        
    finally:
        # Clean up temporary file (keep permanent file)
        if temp_audio_path and os.path.exists(temp_audio_path):
            try:
                os.unlink(temp_audio_path)
            except:
                pass

@app.get("/v1/classes/{class_id}/student-questions")
async def get_student_questions(class_id: str, db: Session = Depends(get_db)):
    """Get all student questions for a class, ordered by arrival time"""
    questions = (
        db.query(StudentQuestion)
        .filter(StudentQuestion.class_id == class_id)
        .order_by(StudentQuestion.created_at.asc())
        .all()
    )
    
    result = []
    for sq in questions:
        user = db.query(User).filter(User.id == sq.user_id).first()
        result.append({
            "id": sq.id,
            "user_id": sq.user_id,
            "user_name": user.name if user else "Anonymous",
            "text": sq.text,
            "status": sq.status,
            "created_at": sq.created_at,
            "audio_path": sq.audio_path  # Include audio path
        })
    
    return result

@app.patch("/v1/student-questions/{sq_id}/status")
async def update_question_status(sq_id: int, status: str, db: Session = Depends(get_db)):
    """Update student question status (answered/dismissed)"""
    sq = db.query(StudentQuestion).filter(StudentQuestion.id == sq_id).first()
    if not sq:
        return JSONResponse({"error": "question not found"}, status_code=404)
    
    db.query(StudentQuestion).filter(StudentQuestion.id == sq_id).update({"status": status})
    db.commit()
    
    return {"ok": True}

@app.get("/v1/classes")
async def list_classes(db: Session = Depends(get_db)):
    """List all classes with teacher and basic counts."""
    classes = db.query(Class).all()
    out = []
    for c in classes:
        teacher = db.query(User).filter(User.id == c.teacher_id).first()
        # counts
        student_count = (
            db.query(Enrollment)
            .join(User, Enrollment.user_id == User.id)
            .filter(Enrollment.class_id == c.id, User.role == "student")
            .count()
        )
        question_count = db.query(Question).filter(Question.class_id == c.id).count()
        answer_count = (
            db.query(Answer)
            .join(Question, Answer.question_id == Question.id)
            .filter(Question.class_id == c.id)
            .count()
        )
        out.append(
            {
                "id": c.id,
                "name": c.name,
                "join_code": c.join_code,
                "teacher": {"id": teacher.id, "name": teacher.name} if teacher else None,
                "counts": {
                    "students": student_count,
                    "questions": question_count,
                    "answers": answer_count,
                },
            }
        )
    return out
@app.get("/v1/classes/{class_id}")
async def get_class(class_id: str, db: Session = Depends(get_db)):
    # Check if class exists by ID or join code
    c = db.query(Class).filter(
        (Class.id == class_id) | (Class.join_code == class_id)
    ).first()
    if not c:
        return JSONResponse({"error": "class not found"}, status_code=404)
    teacher = db.query(User).filter(User.id == c.teacher_id).first()
    student_count = (
        db.query(Enrollment)
        .join(User, Enrollment.user_id == User.id)
        .filter(Enrollment.class_id == c.id, User.role == "student")
        .count()
    )
    log_event("CLASS:INFO", f"Class {class_id} info requested. Student count: {student_count}")
    question_count = db.query(Question).filter(Question.class_id == c.id).count()
    answer_count = (
        db.query(Answer)
        .join(Question, Answer.question_id == Question.id)
        .filter(Question.class_id == c.id)
        .count()
    )
    return {
        "id": c.id,
        "name": c.name,
        "join_code": c.join_code,
        "teacher_name": teacher.name if teacher else "Unknown",
        "teacher": {"id": teacher.id, "name": teacher.name} if teacher else None,
        "student_count": student_count,
        "counts": {
            "students": student_count,
            "questions": question_count,
            "answers": answer_count,
        },
    }
@app.get("/v1/classes/{class_id}/students")
async def list_class_students(class_id: str, db: Session = Depends(get_db)):
    # Check if class exists by ID or join code
    c = db.query(Class).filter(
        (Class.id == class_id) | (Class.join_code == class_id)
    ).first()
    if not c:
        return JSONResponse({"error": "class not found"}, status_code=404)
    enrolls = (
        db.query(Enrollment, User)
        .join(User, Enrollment.user_id == User.id)
        .filter(Enrollment.class_id == c.id, User.role == "student")
        .all()
    )
    students = []
    for _, u in enrolls:
        students.append({"id": u.id, "name": u.name, "student_id": u.student_id})
    return students
@app.post("/v1/classes/{class_id}/close")
async def close_class(class_id: str, request: Request, db: Session = Depends(get_db)):
    # Check if class exists by ID or join code
    c = db.query(Class).filter(
        (Class.id == class_id) | (Class.join_code == class_id)
    ).first()
    if not c:
        return JSONResponse({"error": "class not found"}, status_code=404)
    
    # Verify teacher auth
    teacher_id = request.headers.get("x-user-id", "")
    if teacher_id != c.teacher_id:
        return JSONResponse({"error": "unauthorized"}, status_code=403)
    
    # Broadcast class closed event to all connected students and teacher (use actual class ID)
    await broadcast_async(c.id, "class:closed", {"message": "The teacher has closed this class session."})
    
    log_event("CLASS:CLOSE", f"Teacher {teacher_id} closed class {c.id}")
    
    return {"ok": True, "message": "Class closed and students notified"}
@app.get("/v1/classes/{class_id}/questions")
async def list_class_questions(class_id: str, db: Session = Depends(get_db)):
    c = db.query(Class).filter(Class.id == class_id).first()
    if not c:
        return JSONResponse({"error": "class not found"}, status_code=404)
    questions = db.query(Question).filter(Question.class_id == class_id).order_by(Question.created_at.asc()).all()
    return [
        {
            "id": q.id,
            "class_id": q.class_id,
            "teacher_id": q.teacher_id,
            "type": q.type,
            "text": q.text,
            "choices": json.loads(cast(str, q.choices)) if q.choices is not None else [],
            "is_active": q.is_active,
            "created_at": q.created_at,
            "audio_path": q.audio_path
        }
        for q in questions
    ]
@app.get("/v1/users/{user_id}")
async def get_user(user_id: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return JSONResponse({"error": "user not found"}, status_code=404)
    return {
        "id": user.id,
        "name": user.name,
        "role": user.role,
        "student_id": user.student_id
    }
@app.get("/v1/questions")
async def list_questions(db: Session = Depends(get_db)):
    """List all questions"""
    questions = db.query(Question).all()
    return [{
        "id": q.id,
        "class_id": q.class_id,
        "teacher_id": q.teacher_id,
        "type": q.type,
        "text": q.text,
        "choices": json.loads(cast(str, q.choices)) if q.choices is not None else [],
        "is_active": q.is_active,
        "created_at": q.created_at,
        "audio_path": q.audio_path
    } for q in questions]
@app.get("/v1/questions/{q_id}")
async def get_question(q_id: str, db: Session = Depends(get_db)):
    """Get a specific question's details"""
    question = db.query(Question).filter(Question.id == q_id).first()
    if not question:
        return JSONResponse({"error": "question not found"}, status_code=404)
    return {
        "id": question.id,
        "class_id": question.class_id,
        "teacher_id": question.teacher_id,
        "type": question.type,
        "text": question.text,
        "choices": json.loads(cast(str, question.choices)) if question.choices is not None else [],
        "is_active": question.is_active,
        "created_at": question.created_at,
        "audio_path": question.audio_path
    }
@app.get("/v1/questions/{q_id}/results")
async def get_results(q_id: str, db: Session = Depends(get_db)):
    question = db.query(Question).filter(Question.id == q_id).first()
    if not question:
        return JSONResponse({"error": "question not found"}, status_code=404)
    # Order answers chronologically (oldest first) for consistent display
    answers = (
        db.query(Answer)
        .filter(Answer.question_id == q_id)
        .order_by(Answer.answered_at.asc())
        .all()
    )
    total = len(answers)
    
    if str(question.type).lower() == "mcq":
        counts = {}
        choices = json.loads(cast(str, question.choices)) if question.choices is not None else []
        for choice in choices:
            counts[choice] = 0
        # prepare samples (first 30) including student names
        samples = []
        for a in answers[:30]:
            if a.payload in counts:
                counts[a.payload] += 1
            u = db.query(User).filter(User.id == a.user_id).first()
            samples.append({
                "user_id": a.user_id,
                "user_name": (u.name if u else None),
                "payload": a.payload,
                "answered_at": a.answered_at,
                "audio_path": a.audio_path
            })
        return {"type": "mcq", "counts": counts, "samples": samples, "total": total}
    else:
        # return first 30 short answers (for demo), include student names
        answer_data = []
        for a in answers[:30]:
            u = db.query(User).filter(User.id == a.user_id).first()
            answer_data.append({
                "user_id": a.user_id,
                "user_name": (u.name if u else None),
                "payload": a.payload,
                "answered_at": a.answered_at,
                "audio_path": a.audio_path
            })
        return {"type": "short", "samples": answer_data, "total": total}

# ----------------- WebSocket for realtime -----------------
@app.websocket("/ws/{class_id}")
async def ws_endpoint(websocket: WebSocket, class_id: str, db: Session = Depends(get_db)):
    await websocket.accept()
    
    # Normalize class_id to always use the full class ID
    class_ = db.query(Class).filter(
        (Class.id == class_id) | (Class.join_code == class_id)
    ).first()
    
    if not class_:
        await websocket.close(code=1008, reason="Class not found")
        return
    
    # Use the actual class ID for the room
    actual_class_id = class_.id
    ws_rooms[actual_class_id].append(websocket)
    
    try:
        while True:
            # Clients can send pings or ignore
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        # prune
        try:
            ws_rooms[actual_class_id].remove(websocket)
        except ValueError:
            pass

# ----------------- Audio file serving -----------------
@app.get("/v1/audio/{filename}")
async def get_audio(filename: str):
    """Serve audio files for playback"""
    audio_path = os.path.join(AUDIO_STORAGE_DIR, filename)
    
    if not os.path.exists(audio_path):
        return JSONResponse({"error": "audio file not found"}, status_code=404)
    
    # Security: Ensure the path doesn't go outside audio_storage directory
    if not os.path.abspath(audio_path).startswith(os.path.abspath(AUDIO_STORAGE_DIR)):
        return JSONResponse({"error": "invalid path"}, status_code=403)
    
    return FileResponse(audio_path, media_type="audio/webm")

if __name__ == "__main__":
    import uvicorn

    # Attempt to free port 8000 if a previous dev server is still running.
    # This is conservative: we only terminate processes owned by the current user
    # whose command contains one of the known dev-server keywords to avoid killing system services.
    def free_port(port: int = 8000, allowed_cmd_keywords=("python", "uvicorn", "node", "gunicorn")):
        try:
            # get PIDs listening on the port
            out = subprocess.check_output(["lsof", "-t", "-sTCP:LISTEN", f"-iTCP:{port}"])
        except subprocess.CalledProcessError:
            # lsof returns non-zero when no process found
            return []

        pids = [p.strip() for p in out.decode().splitlines() if p.strip()]
        killed = []
        me = getpass.getuser()
        for pid in pids:
            try:
                # get command and owner for the pid
                cmd = subprocess.check_output(["ps", "-p", pid, "-o", "comm="]).decode().strip()
                owner = subprocess.check_output(["ps", "-p", pid, "-o", "user="]).decode().strip()
            except Exception:
                continue

            if owner != me:
                # skip processes not owned by current user
                continue

            if not any(k in cmd.lower() for k in allowed_cmd_keywords):
                # skip if the command doesn't look like a dev server
                continue

            try:
                pid_int = int(pid)
                print(f"Stopping process {pid_int} ({cmd}) listening on port {port}...")
                os.kill(pid_int, signal.SIGTERM)
                # wait briefly for graceful shutdown
                for _ in range(10):
                    time.sleep(0.2)
                    # check if still exists
                    try:
                        os.kill(pid_int, 0)
                    except OSError:
                        pid_int = None
                        break
                if pid_int is not None:
                    print(f"Process {pid} did not exit, sending SIGKILL...")
                    os.kill(pid_int, signal.SIGKILL)
                killed.append(pid)
            except Exception as e:
                print(f"Failed to stop pid {pid}: {e}")

        return killed

    try:
        killed = free_port(8000)
        if killed:
            print("Freed port 8000 by stopping: ", ",".join(killed))
    except FileNotFoundError:
        # lsof/ps may not be available on some systems; ignore and continue
        pass

    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=True)
