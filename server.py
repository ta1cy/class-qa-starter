# FastAPI classroom Q&A (minimal starter)
# Run: 1) pip install fastapi uvicorn "python-multipart"  2) python server.py
# Open: http://127.0.0.1:8000/static/teacher.html  and  http://127.0.0.1:8000/static/student.html

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, Depends
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uuid
from typing import Dict, List, Any, DefaultDict
from collections import defaultdict
import subprocess
import os
import signal
import time
import getpass

app = FastAPI(title="Class Q&A Starter")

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
from database import SessionLocal, User, Class, Enrollment, Question, Answer
import json

# Dependency to get DB session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# active WebSocket connections per class
ws_rooms: DefaultDict[str, List[WebSocket]] = defaultdict(list)

# ----------------- Models -----------------
class CreateClassIn(BaseModel):
    name: str
    teacher_name: str

class JoinClassIn(BaseModel):
    name: str
    student_id: str = ""

class CreateQuestionIn(BaseModel):
    type: str  # "mcq" | "short"
    text: str
    choices: List[str] = []  # if mcq

class SubmitAnswerIn(BaseModel):
    user_id: str
    payload: Any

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

def mcq_aggregate(q_id: str):
    q = questions[q_id]
    labels = q.get("choices", [])
    counts = {label: 0 for label in labels}
    for a in answers[q_id]:
        v = a.get("payload")
        if isinstance(v, str) and v in counts:
            counts[v] += 1
    return counts

# ----------------- Routes -----------------
@app.post("/v1/classes")
async def create_class(body: CreateClassIn, db: SessionLocal = Depends(get_db)):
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
    return {"class_id": class_id, "join_code": join_code, "teacher_id": teacher_id}

@app.post("/v1/classes/{class_id}/join")
async def join_class(class_id: str, body: JoinClassIn, db: SessionLocal = Depends(get_db)):
    # Check if class exists
    class_ = db.query(Class).filter(Class.id == class_id).first()
    if not class_:
        return JSONResponse({"error": "class not found"}, status_code=404)
    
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
        class_id=class_id,
        user_id=user_id
    )
    db.add(enrollment)
    
    db.commit()
    return {"user_id": user_id, "class_id": class_id}

@app.post("/v1/classes/{class_id}/questions")
async def create_question(class_id: str, body: CreateQuestionIn, request: Request, db: SessionLocal = Depends(get_db)):
    # Check if class exists
    class_ = db.query(Class).filter(Class.id == class_id).first()
    if not class_:
        return JSONResponse({"error": "class not found"}, status_code=404)
    
    # Treat request header X-User-Id as teacher (MVP auth)
    teacher_id = request.headers.get("x-user-id", "")
    teacher = db.query(User).filter(User.id == teacher_id, User.role == "teacher").first()
    if not teacher:
        return JSONResponse({"error": "teacher auth required via X-User-Id"}, status_code=401)
    
    q_id = str(uuid.uuid4())[:8]
    question = Question(
        id=q_id,
        class_id=class_id,
        teacher_id=teacher_id,
        type=body.type,
        text=body.text,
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
        "choices": json.loads(question.choices) if question.choices else [],
        "is_active": question.is_active,
        "created_at": question.created_at
    }
    
    # notify room
    await broadcast_async(class_id, "question:new", q)
    return q

@app.post("/v1/questions/{q_id}/answers")
async def submit_answer(q_id: str, body: SubmitAnswerIn, db: SessionLocal = Depends(get_db)):
    question = db.query(Question).filter(Question.id == q_id).first()
    if not question:
        return JSONResponse({"error": "question not found"}, status_code=404)
    if not question.is_active:
        return JSONResponse({"error": "question closed"}, status_code=400)
    
    answer = Answer(
        question_id=q_id,
        user_id=body.user_id,
        payload=str(body.payload),
        answered_at=time.time()
    )
    db.add(answer)
    db.commit()
    
    # push partial aggregate for mcq
    if question.type == "mcq":
        answers = db.query(Answer).filter(Answer.question_id == q_id).all()
        counts = {}
        choices = json.loads(question.choices) if question.choices else []
        for choice in choices:
            counts[choice] = 0
        for a in answers:
            if a.payload in counts:
                counts[a.payload] += 1
        await broadcast_async(question.class_id, "results:update", {"q_id": q_id, "counts": counts})
    
    return {"ok": True}

@app.post("/v1/questions/{q_id}/close")
async def close_question(q_id: str, request: Request, db: SessionLocal = Depends(get_db)):
    question = db.query(Question).filter(Question.id == q_id).first()
    if not question:
        return JSONResponse({"error": "question not found"}, status_code=404)
    
    # auth check
    teacher_id = request.headers.get("x-user-id", "")
    if teacher_id != question.teacher_id:
        return JSONResponse({"error": "only teacher can close"}, status_code=401)
    
    question.is_active = False
    db.commit()
    
    await broadcast_async(question.class_id, "question:closed", {"q_id": q_id})
    return {"ok": True}

@app.get("/v1/users/{user_id}")
async def get_user(user_id: str, db: SessionLocal = Depends(get_db)):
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
async def list_questions(db: SessionLocal = Depends(get_db)):
    """List all questions"""
    questions = db.query(Question).all()
    return [{
        "id": q.id,
        "class_id": q.class_id,
        "teacher_id": q.teacher_id,
        "type": q.type,
        "text": q.text,
        "choices": json.loads(q.choices) if q.choices else [],
        "is_active": q.is_active,
        "created_at": q.created_at
    } for q in questions]

@app.get("/v1/questions/{q_id}")
async def get_question(q_id: str, db: SessionLocal = Depends(get_db)):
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
        "choices": json.loads(question.choices) if question.choices else [],
        "is_active": question.is_active,
        "created_at": question.created_at
    }

@app.get("/v1/questions/{q_id}/results")
async def get_results(q_id: str, db: SessionLocal = Depends(get_db)):
    question = db.query(Question).filter(Question.id == q_id).first()
    if not question:
        return JSONResponse({"error": "question not found"}, status_code=404)
    
    answers = db.query(Answer).filter(Answer.question_id == q_id).all()
    total = len(answers)
    
    if question.type == "mcq":
        counts = {}
        choices = json.loads(question.choices) if question.choices else []
        for choice in choices:
            counts[choice] = 0
        for answer in answers:
            if answer.payload in counts:
                counts[answer.payload] += 1
        return {"type": "mcq", "counts": counts, "total": total}
    else:
        # return first 30 short answers (for demo)
        answer_data = []
        for answer in answers[:30]:
            answer_data.append({
                "user_id": answer.user_id,
                "payload": answer.payload,
                "answered_at": answer.answered_at
            })
        return {"type": "short", "samples": answer_data, "total": total}

# ----------------- WebSocket for realtime -----------------
@app.websocket("/ws/{class_id}")
async def ws_endpoint(websocket: WebSocket, class_id: str):
    await websocket.accept()
    ws_rooms[class_id].append(websocket)
    try:
        while True:
            # Clients can send pings or ignore
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        # prune
        try:
            ws_rooms[class_id].remove(websocket)
        except ValueError:
            pass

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
