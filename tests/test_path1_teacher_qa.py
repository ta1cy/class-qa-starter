"""
Tests for Path 1: Teacher Q&A System
Teacher broadcasts questions → Students answer → Teacher views results
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from server import app
from database import Base, get_db

# Create test database
TEST_DATABASE_URL = "sqlite:///./test_qa.db"
engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db

@pytest.fixture(scope="function")
def client():
    """Create a fresh database and test client for each test"""
    Base.metadata.create_all(bind=engine)
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)

@pytest.fixture
def test_class(client):
    """Create a test class and return class_id and teacher_id"""
    response = client.post("/v1/classes", json={
        "name": "Test Class",
        "teacher_name": "Prof. Test"
    })
    assert response.status_code == 200
    data = response.json()
    return {
        "class_id": data["class_id"],
        "teacher_id": data["teacher_id"],
        "join_code": data["join_code"]
    }

@pytest.fixture
def test_student(client, test_class):
    """Join a student to the test class"""
    response = client.post(f"/v1/classes/{test_class['class_id']}/join", json={
        "name": "Student One",
        "student_id": "S001"
    })
    assert response.status_code == 200
    return response.json()["user_id"]

class TestClassCreation:
    """Test class creation and joining"""
    
    def test_create_class(self, client):
        """Test creating a new class"""
        response = client.post("/v1/classes", json={
            "name": "Math 101",
            "teacher_name": "Prof. Smith"
        })
        assert response.status_code == 200
        data = response.json()
        assert "class_id" in data
        assert "teacher_id" in data
        assert "join_code" in data
    
    def test_join_class(self, client, test_class):
        """Test student joining a class"""
        response = client.post(f"/v1/classes/{test_class['class_id']}/join", json={
            "name": "Alice",
            "student_id": "A123"
        })
        assert response.status_code == 200
        data = response.json()
        assert "user_id" in data
        assert data["class_id"] == test_class["class_id"]
    
    def test_join_nonexistent_class(self, client):
        """Test joining a class that doesn't exist"""
        response = client.post("/v1/classes/INVALID/join", json={
            "name": "Bob",
            "student_id": "B456"
        })
        assert response.status_code == 404

class TestMCQFlow:
    """Test Multiple Choice Question flow"""
    
    def test_create_mcq_question(self, client, test_class):
        """Test teacher creating an MCQ question"""
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "mcq",
                "text": "What is 2+2?",
                "choices": ["3", "4", "5", "6"],
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["type"] == "mcq"
        assert data["text"] == "What is 2+2?"
        assert len(data["choices"]) == 4
        assert data["is_active"] is True
    
    def test_submit_mcq_answer(self, client, test_class, test_student):
        """Test student submitting MCQ answer"""
        # Create question
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "mcq",
                "text": "What is 2+2?",
                "choices": ["3", "4", "5", "6"],
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        q_id = q_response.json()["id"]
        
        # Submit answer
        response = client.post(
            f"/v1/questions/{q_id}/answers",
            json={
                "user_id": test_student,
                "payload": "4",
                "use_ai": False
            }
        )
        assert response.status_code == 200
        assert response.json()["ok"] is True
    
    def test_get_mcq_results(self, client, test_class, test_student):
        """Test getting MCQ results"""
        # Create question
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "mcq",
                "text": "What is 2+2?",
                "choices": ["3", "4", "5", "6"],
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        q_id = q_response.json()["id"]
        
        # Submit answer
        client.post(
            f"/v1/questions/{q_id}/answers",
            json={"user_id": test_student, "payload": "4", "use_ai": False}
        )
        
        # Get results
        response = client.get(f"/v1/questions/{q_id}/results")
        assert response.status_code == 200
        data = response.json()
        assert data["type"] == "mcq"
        assert "counts" in data
        assert data["counts"]["4"] == 1
        assert len(data["samples"]) == 1
        assert data["samples"][0]["payload"] == "4"

class TestShortAnswerFlow:
    """Test Short Answer Question flow"""
    
    def test_create_short_question(self, client, test_class):
        """Test teacher creating a short answer question"""
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "Explain photosynthesis",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["type"] == "short"
        assert data["is_active"] is True
    
    def test_submit_short_answer(self, client, test_class, test_student):
        """Test student submitting short answer"""
        # Create question
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "What is your favorite color?",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        q_id = q_response.json()["id"]
        
        # Submit answer
        response = client.post(
            f"/v1/questions/{q_id}/answers",
            json={
                "user_id": test_student,
                "payload": "Blue is my favorite color",
                "use_ai": False
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert "processed_answer" in data
    
    def test_get_short_results(self, client, test_class, test_student):
        """Test getting short answer results"""
        # Create question
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "What is your favorite color?",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        q_id = q_response.json()["id"]
        
        # Submit answer
        client.post(
            f"/v1/questions/{q_id}/answers",
            json={
                "user_id": test_student,
                "payload": "Blue",
                "use_ai": False
            }
        )
        
        # Get results
        response = client.get(f"/v1/questions/{q_id}/results")
        assert response.status_code == 200
        data = response.json()
        assert data["type"] == "short"
        assert len(data["samples"]) == 1
        assert data["samples"][0]["payload"] == "Blue"

class TestQuestionLifecycle:
    """Test question lifecycle (active → closed)"""
    
    def test_close_question(self, client, test_class):
        """Test teacher closing a question"""
        # Create question
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "mcq",
                "text": "Test question",
                "choices": ["A", "B"],
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        q_id = q_response.json()["id"]
        
        # Close question
        response = client.post(
            f"/v1/questions/{q_id}/close",
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        assert response.status_code == 200
        assert response.json()["ok"] is True
    
    def test_cannot_answer_closed_question(self, client, test_class, test_student):
        """Test that students cannot answer closed questions"""
        # Create and close question
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "mcq",
                "text": "Test question",
                "choices": ["A", "B"],
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        q_id = q_response.json()["id"]
        
        client.post(
            f"/v1/questions/{q_id}/close",
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        # Try to answer
        response = client.post(
            f"/v1/questions/{q_id}/answers",
            json={"user_id": test_student, "payload": "A", "use_ai": False}
        )
        assert response.status_code == 400

class TestClassEndpoints:
    """Test class-scoped endpoints"""
    
    def test_list_classes(self, client, test_class):
        """Test listing all classes"""
        response = client.get("/v1/classes")
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 1
        assert any(c["id"] == test_class["class_id"] for c in data)
    
    def test_get_class_details(self, client, test_class):
        """Test getting class details"""
        response = client.get(f"/v1/classes/{test_class['class_id']}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == test_class["class_id"]
        assert "teacher" in data
    
    def test_get_class_students(self, client, test_class, test_student):
        """Test getting students in a class"""
        response = client.get(f"/v1/classes/{test_class['class_id']}/students")
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 1
        assert any(s["id"] == test_student for s in data)
    
    def test_get_class_questions(self, client, test_class):
        """Test getting questions for a class"""
        # Create a question
        client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "mcq",
                "text": "Test",
                "choices": ["A", "B"],
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        response = client.get(f"/v1/classes/{test_class['class_id']}/questions")
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 1
