"""
Tests for Path 2: Student Questions System
Students ask questions → Teacher views questions
This is SEPARATE from Path 1 (Teacher Q&A)
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from unittest.mock import patch
import sys
import os
import time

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
def test_students(client, test_class):
    """Create multiple students in the test class"""
    students = []
    for i in range(3):
        response = client.post(f"/v1/classes/{test_class['class_id']}/join", json={
            "name": f"Student {i+1}",
            "student_id": f"S00{i+1}"
        })
        assert response.status_code == 200
        students.append(response.json()["user_id"])
    return students

class TestStudentQuestionSubmission:
    """Test students submitting questions to teacher"""
    
    def test_student_asks_question(self, client, test_class, test_students):
        """Test student submitting a question"""
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions",
            json={
                "user_id": test_students[0],
                "text": "Can you explain the homework assignment?"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert "question_id" in data
    
    def test_multiple_students_ask_questions(self, client, test_class, test_students):
        """Test multiple students asking questions"""
        questions = [
            "What time is the exam?",
            "Can I submit late?",
            "Where is office hours?"
        ]
        
        for i, student_id in enumerate(test_students):
            response = client.post(
                f"/v1/classes/{test_class['class_id']}/student-questions",
                json={
                    "user_id": student_id,
                    "text": questions[i]
                }
            )
            assert response.status_code == 200
            time.sleep(0.01)  # Small delay to ensure different timestamps
    
    def test_student_question_to_nonexistent_class(self, client, test_students):
        """Test submitting question to non-existent class"""
        response = client.post(
            "/v1/classes/INVALID/student-questions",
            json={
                "user_id": test_students[0],
                "text": "Test question"
            }
        )
        assert response.status_code == 404

class TestTeacherViewingQuestions:
    """Test teacher viewing incoming student questions"""
    
    def test_get_empty_student_questions(self, client, test_class):
        """Test getting student questions when there are none"""
        response = client.get(f"/v1/classes/{test_class['class_id']}/student-questions")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 0
    
    def test_get_student_questions(self, client, test_class, test_students):
        """Test teacher getting student questions"""
        # Students ask questions (with AI disabled for predictable test)
        questions = [
            "First question",
            "Second question",
            "Third question"
        ]
        
        for i, student_id in enumerate(test_students):
            client.post(
                f"/v1/classes/{test_class['class_id']}/student-questions",
                json={
                    "user_id": student_id,
                    "text": questions[i],
                    "use_ai": False  # Disable AI for predictable test
                }
            )
            time.sleep(0.01)
        
        # Teacher retrieves questions
        response = client.get(f"/v1/classes/{test_class['class_id']}/student-questions")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 3
        
        # Verify questions are ordered by arrival time (chronological)
        for i in range(len(data)):
            assert data[i]["text"] == questions[i]
            assert "user_name" in data[i]
            assert "created_at" in data[i]
            assert "status" in data[i]
    
    def test_questions_ordered_by_time(self, client, test_class, test_students):
        """Test that questions are returned in chronological order"""
        # Submit questions with delays
        timestamps = []
        for i, student_id in enumerate(test_students):
            response = client.post(
                f"/v1/classes/{test_class['class_id']}/student-questions",
                json={
                    "user_id": student_id,
                    "text": f"Question at time {i}"
                }
            )
            timestamps.append(time.time())
            time.sleep(0.02)
        
        # Get questions
        response = client.get(f"/v1/classes/{test_class['class_id']}/student-questions")
        data = response.json()
        
        # Verify chronological order (oldest first)
        for i in range(len(data) - 1):
            assert data[i]["created_at"] <= data[i+1]["created_at"]
    
    def test_student_info_included(self, client, test_class, test_students):
        """Test that student information is included in questions"""
        client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions",
            json={
                "user_id": test_students[0],
                "text": "Test question"
            }
        )
        
        response = client.get(f"/v1/classes/{test_class['class_id']}/student-questions")
        data = response.json()
        assert len(data) == 1
        assert data[0]["user_id"] == test_students[0]
        assert data[0]["user_name"] == "Student 1"
        assert data[0]["status"] == "pending"

class TestQuestionStatus:
    """Test updating question status"""
    
    def test_update_question_status(self, client, test_class, test_students):
        """Test updating student question status"""
        # Student asks question
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions",
            json={
                "user_id": test_students[0],
                "text": "Test question"
            }
        )
        question_id = response.json()["question_id"]
        
        # Update status to answered
        response = client.patch(
            f"/v1/student-questions/{question_id}/status",
            params={"status": "answered"}
        )
        assert response.status_code == 200
        assert response.json()["ok"] is True
    
    def test_update_question_to_handled(self, client, test_class, test_students):
        """Test updating student question status to handled"""
        # Student asks question
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions",
            json={
                "user_id": test_students[0],
                "text": "Test question",
                "use_ai": False
            }
        )
        question_id = response.json()["question_id"]
        
        # Teacher marks as handled
        response = client.patch(
            f"/v1/student-questions/{question_id}/status",
            params={"status": "handled"}
        )
        assert response.status_code == 200
        assert response.json()["ok"] is True
        
        # Verify status changed
        questions = client.get(
            f"/v1/classes/{test_class['class_id']}/student-questions"
        ).json()
        assert questions[0]["status"] == "handled"
    
    def test_update_nonexistent_question(self, client):
        """Test updating status of non-existent question"""
        response = client.patch(
            "/v1/student-questions/99999/status",
            params={"status": "answered"}
        )
        assert response.status_code == 404

class TestSeparationFromPath1:
    """Test that student questions are separate from teacher Q&A"""
    
    def test_student_questions_independent_of_teacher_qa(self, client, test_class, test_students):
        """Verify student questions and teacher Q&A are separate systems"""
        # Path 1: Teacher creates a question for students to answer
        teacher_q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "mcq",
                "text": "What is 2+2?",
                "choices": ["3", "4"],
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        teacher_q_id = teacher_q_response.json()["id"]
        
        # Student answers teacher's question (Path 1)
        client.post(
            f"/v1/questions/{teacher_q_id}/answers",
            json={"user_id": test_students[0], "payload": "4", "use_ai": False}
        )
        
        # Path 2: Student asks teacher a question
        student_q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions",
            json={
                "user_id": test_students[0],
                "text": "Can you clarify the concept?",
                "use_ai": False  # Disable AI for predictable test
            }
        )
        
        # Verify Path 1 results (teacher Q&A)
        path1_response = client.get(f"/v1/questions/{teacher_q_id}/results")
        assert path1_response.status_code == 200
        path1_data = path1_response.json()
        assert path1_data["type"] == "mcq"
        assert len(path1_data["samples"]) == 1
        
        # Verify Path 2 results (student questions)
        path2_response = client.get(f"/v1/classes/{test_class['class_id']}/student-questions")
        assert path2_response.status_code == 200
        path2_data = path2_response.json()
        assert len(path2_data) == 1
        assert path2_data[0]["text"] == "Can you clarify the concept?"
        
        # Verify they are separate: student question doesn't appear in teacher Q&A results
        assert "Can you clarify" not in str(path1_data)
        
        # Verify teacher Q&A doesn't appear in student questions
        assert "What is 2+2?" not in str(path2_data)
    
    def test_different_database_tables(self, client, test_class, test_students):
        """Test that Path 1 and Path 2 use different tables"""
        # Create both types
        # Path 1: Teacher Q&A
        teacher_q = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "Teacher question",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        client.post(
            f"/v1/questions/{teacher_q.json()['id']}/answers",
            json={"user_id": test_students[0], "payload": "Answer", "use_ai": False}
        )
        
        # Path 2: Student question
        client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions",
            json={
                "user_id": test_students[0],
                "text": "Student question",
                "use_ai": False  # Disable AI for predictable test
            }
        )
        
        # List all teacher questions (Path 1)
        teacher_questions = client.get("/v1/questions").json()
        assert any(q["text"] == "Teacher question" for q in teacher_questions)
        assert not any(q["text"] == "Student question" for q in teacher_questions)
        
        # List student questions (Path 2)
        student_questions = client.get(
            f"/v1/classes/{test_class['class_id']}/student-questions"
        ).json()
        assert any(q["text"] == "Student question" for q in student_questions)
        assert not any(q["text"] == "Teacher question" for q in student_questions)

class TestEdgeCases:
    """Test edge cases for student questions"""
    
    def test_empty_question_text(self, client, test_class, test_students):
        """Test submitting empty question"""
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions",
            json={
                "user_id": test_students[0],
                "text": ""
            }
        )
        # Should still accept (validation can be added later if needed)
        assert response.status_code == 200
    
    def test_very_long_question(self, client, test_class, test_students):
        """Test submitting very long question"""
        long_text = "A" * 10000
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions",
            json={
                "user_id": test_students[0],
                "text": long_text,
                "use_ai": False  # Disable AI to preserve exact length
            }
        )
        assert response.status_code == 200
        
        # Verify it's stored correctly
        questions = client.get(
            f"/v1/classes/{test_class['class_id']}/student-questions"
        ).json()
        assert len(questions[0]["text"]) == 10000
    
    def test_special_characters_in_question(self, client, test_class, test_students):
        """Test question with special characters"""
        special_text = "Question with <html>, 'quotes', \"double\", & symbols 🎉"
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions",
            json={
                "user_id": test_students[0],
                "text": special_text,
                "use_ai": False  # Disable AI to preserve exact text
            }
        )
        assert response.status_code == 200
        
        questions = client.get(
            f"/v1/classes/{test_class['class_id']}/student-questions"
        ).json()
        assert questions[0]["text"] == special_text

class TestAIFormalizationForStudentQuestions:
    """Test AI formalization for student questions"""
    
    @patch('server.formalize_question_with_chatgpt')
    def test_student_question_with_ai_enabled(self, mock_formalize, client, test_class, test_students):
        """Test student question with AI formalization"""
        mock_formalize.return_value = "Could you please explain the homework assignment?"
        
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions",
            json={
                "user_id": test_students[0],
                "text": "can u explain hw",
                "use_ai": True
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert "question_id" in data
        assert "processed_question" in data
        assert data["processed_question"] == "Could you please explain the homework assignment?"
        mock_formalize.assert_called_once_with("can u explain hw")
        
        # Verify formalized text is stored
        questions = client.get(
            f"/v1/classes/{test_class['class_id']}/student-questions"
        ).json()
        assert questions[0]["text"] == "Could you please explain the homework assignment?"
    
    def test_student_question_with_ai_disabled(self, client, test_class, test_students):
        """Test student question without AI formalization"""
        original_text = "can u explain hw"
        
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions",
            json={
                "user_id": test_students[0],
                "text": original_text,
                "use_ai": False
            }
        )
        
        assert response.status_code == 200
        
        # Verify original text is preserved
        questions = client.get(
            f"/v1/classes/{test_class['class_id']}/student-questions"
        ).json()
        assert questions[0]["text"] == original_text
    
    def test_student_question_ai_default_true(self, client, test_class, test_students):
        """Test that use_ai defaults to True for student questions"""
        with patch('server.formalize_question_with_chatgpt') as mock:
            mock.return_value = "Formalized question"
            
            # Don't include use_ai parameter
            response = client.post(
                f"/v1/classes/{test_class['class_id']}/student-questions",
                json={
                    "user_id": test_students[0],
                    "text": "test question"
                }
            )
            
            assert response.status_code == 200
            # Should have called AI formalization by default
            mock.assert_called_once()
    
    @patch('server.formalize_question_with_chatgpt')
    def test_student_question_ai_fallback(self, mock_formalize, client, test_class, test_students):
        """Test fallback when AI fails for student questions"""
        mock_formalize.side_effect = Exception("OpenAI API error")
        original_text = "test question"
        
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions",
            json={
                "user_id": test_students[0],
                "text": original_text,
                "use_ai": True
            }
        )
        
        # Should succeed with original text
        assert response.status_code == 200
        
        # Verify original text is used as fallback
        questions = client.get(
            f"/v1/classes/{test_class['class_id']}/student-questions"
        ).json()
        assert questions[0]["text"] == original_text

