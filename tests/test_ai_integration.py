"""
Tests for AI Integration Features
Tests context-aware processing, AI toggles, and fallback behavior
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from unittest.mock import patch, AsyncMock, MagicMock
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from server import app, formalize_question_with_chatgpt, formalize_answer_with_chatgpt
from database import Base, get_db

# Create test database
TEST_DATABASE_URL = "sqlite:///./test_qa.db"
engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def override_get_db():
    db = TestingSessionLocal()
    try:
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
    """Create a test student"""
    response = client.post(f"/v1/classes/{test_class['class_id']}/join", json={
        "name": "Test Student",
        "student_id": "S001"
    })
    assert response.status_code == 200
    return response.json()["user_id"]

class TestQuestionFormalization:
    """Test AI formalization of teacher questions"""
    
    @patch('server.formalize_question_with_chatgpt')
    def test_question_with_ai_enabled(self, mock_formalize, client, test_class):
        """Test creating question with AI formalization enabled"""
        mock_formalize.return_value = "Formalized question text"
        
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "what is capital of france",
                "use_ai": True
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        assert response.status_code == 200
        mock_formalize.assert_called_once_with("what is capital of france")
    
    def test_question_with_ai_disabled(self, client, test_class):
        """Test creating question with AI disabled"""
        original_text = "what is capital of france"
        
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": original_text,
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        assert response.status_code == 200
        question_id = response.json()["id"]
        
        # Verify question text wasn't modified
        questions = client.get("/v1/questions").json()
        question = next(q for q in questions if q["id"] == question_id)
        assert question["text"] == original_text
    
    def test_question_ai_default_true(self, client, test_class):
        """Test that use_ai defaults to True when not specified"""
        # When use_ai is not in request, it should default to True
        with patch('server.formalize_question_with_chatgpt') as mock:
            mock.return_value = "Formalized"
            
            response = client.post(
                f"/v1/classes/{test_class['class_id']}/questions",
                json={
                    "type": "short",
                    "text": "test question"
                },
                headers={"X-User-Id": test_class["teacher_id"]}
            )
            
            assert response.status_code == 200

class TestAnswerFormalization:
    """Test AI formalization of student answers with context"""
    
    @patch('server.formalize_answer_with_chatgpt')
    def test_answer_with_ai_enabled(self, mock_formalize, client, test_class, test_student):
        """Test submitting answer with AI formalization enabled"""
        mock_formalize.return_value = "10 o'clock"
        
        # Create question
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "What time is it?",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        # Submit answer with AI
        response = client.post(
            f"/v1/questions/{question_id}/answers",
            json={
                "user_id": test_student,
                "payload": "10",
                "use_ai": True
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify formalization was called with context
        mock_formalize.assert_called_once_with("10", "What time is it?")
        
        # Verify processed answer is returned
        assert "processed_answer" in data
        assert data["processed_answer"] == "10 o'clock"
    
    def test_answer_with_ai_disabled(self, client, test_class, test_student):
        """Test submitting answer with AI disabled"""
        # Create question
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "What time is it?",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        # Submit answer without AI
        response = client.post(
            f"/v1/questions/{question_id}/answers",
            json={
                "user_id": test_student,
                "payload": "10",
                "use_ai": False
            }
        )
        
        assert response.status_code == 200
        
        # Verify answer wasn't modified
        results = client.get(f"/v1/questions/{question_id}/results").json()
        assert results["samples"][0]["payload"] == "10"
    
    def test_answer_context_awareness(self, client, test_class, test_student):
        """Test that answer formalization includes question context"""
        with patch('server.formalize_answer_with_chatgpt') as mock:
            mock.return_value = "Paris, the capital of France"
            
            # Create question
            q_response = client.post(
                f"/v1/classes/{test_class['class_id']}/questions",
                json={
                    "type": "short",
                    "text": "What is the capital of France?",
                    "use_ai": False
                },
                headers={"X-User-Id": test_class["teacher_id"]}
            )
            question_id = q_response.json()["id"]
            
            # Submit answer
            client.post(
                f"/v1/questions/{question_id}/answers",
                json={
                    "user_id": test_student,
                    "payload": "paris",
                    "use_ai": True
                }
            )
            
            # Verify question text was passed to formalization
            mock.assert_called_once_with("paris", "What is the capital of France?")
    
    def test_mcq_answer_no_ai_processing(self, client, test_class, test_student):
        """Test that MCQ answers don't get AI processing even if enabled"""
        # Create MCQ
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "mcq",
                "text": "What is 2+2?",
                "choices": ["3", "4", "5"],
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        # Submit MCQ answer with use_ai=True (should be ignored)
        response = client.post(
            f"/v1/questions/{question_id}/answers",
            json={
                "user_id": test_student,
                "payload": "4",
                "use_ai": True
            }
        )
        
        assert response.status_code == 200
        
        # Verify answer wasn't processed
        results = client.get(f"/v1/questions/{question_id}/results").json()
        assert results["samples"][0]["payload"] == "4"

class TestAIFallback:
    """Test graceful fallback when AI is unavailable"""
    
    @patch('server.formalize_question_with_chatgpt')
    def test_question_fallback_on_ai_error(self, mock_formalize, client, test_class):
        """Test that original text is used when AI fails"""
        mock_formalize.side_effect = Exception("OpenAI API error")
        
        original_text = "Test question"
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": original_text,
                "use_ai": True
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        # Should succeed with original text
        assert response.status_code == 200
        question_id = response.json()["id"]
        
        questions = client.get("/v1/questions").json()
        question = next(q for q in questions if q["id"] == question_id)
        assert question["text"] == original_text
    
    @patch('server.formalize_answer_with_chatgpt')
    def test_answer_fallback_on_ai_error(self, mock_formalize, client, test_class, test_student):
        """Test that original answer is used when AI fails"""
        mock_formalize.side_effect = Exception("OpenAI API error")
        
        # Create question
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "Test question",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        # Submit answer
        response = client.post(
            f"/v1/questions/{question_id}/answers",
            json={
                "user_id": test_student,
                "payload": "test answer",
                "use_ai": True
            }
        )
        
        # Should succeed with original answer
        assert response.status_code == 200
        
        results = client.get(f"/v1/questions/{question_id}/results").json()
        assert results["samples"][0]["payload"] == "test answer"

class TestProcessedAnswerFeedback:
    """Test that students receive feedback when answer is processed"""
    
    @patch('server.formalize_answer_with_chatgpt')
    def test_processed_answer_returned_when_different(self, mock_formalize, client, test_class, test_student):
        """Test that processed_answer is returned when AI makes changes"""
        mock_formalize.return_value = "Ten o'clock"
        
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "What time?",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        response = client.post(
            f"/v1/questions/{question_id}/answers",
            json={
                "user_id": test_student,
                "payload": "10",
                "use_ai": True
            }
        )
        
        data = response.json()
        assert data["processed_answer"] == "Ten o'clock"
        assert data["processed_answer"] != "10"
    
    @patch('server.formalize_answer_with_chatgpt')
    def test_processed_answer_same_as_original(self, mock_formalize, client, test_class, test_student):
        """Test processed_answer when AI doesn't change the text"""
        mock_formalize.return_value = "Paris"
        
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "Capital of France?",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        response = client.post(
            f"/v1/questions/{question_id}/answers",
            json={
                "user_id": test_student,
                "payload": "Paris",
                "use_ai": True
            }
        )
        
        data = response.json()
        assert data["processed_answer"] == "Paris"
    
    def test_no_processed_answer_when_ai_disabled(self, client, test_class, test_student):
        """Test that processed_answer equals original when AI is disabled"""
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "Test?",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        response = client.post(
            f"/v1/questions/{question_id}/answers",
            json={
                "user_id": test_student,
                "payload": "test answer",
                "use_ai": False
            }
        )
        
        data = response.json()
        assert data["processed_answer"] == "test answer"

class TestAIPrefixRemoval:
    """Test that common AI prefixes are removed from formalized text"""
    
    @patch('server.openai_client')
    def test_removes_formalized_prefix(self, mock_client, client, test_class, test_student):
        """Test removal of 'The student's response can be formalized as:' prefix"""
        # Create question
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "What is the capital?",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        # Mock ChatGPT response with prefix
        mock_completion = MagicMock()
        mock_completion.choices = [MagicMock()]
        mock_completion.choices[0].message.content = "The student's response can be formalized as: Paris is the capital of France."
        mock_client.chat.completions.create.return_value = mock_completion
        
        # Submit answer
        response = client.post(
            f"/v1/questions/{question_id}/answers",
            json={
                "user_id": test_student,
                "payload": "paris",
                "use_ai": True
            }
        )
        
        data = response.json()
        # Prefix should be removed
        assert not data["processed_answer"].startswith("The student's response can be formalized as:")
        assert data["processed_answer"] == "Paris is the capital of France."
    
    @patch('server.openai_client')
    def test_removes_answer_prefix(self, mock_client, client, test_class, test_student):
        """Test removal of 'The student's answer can be formalized as:' prefix"""
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "Test question",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        mock_completion = MagicMock()
        mock_completion.choices = [MagicMock()]
        mock_completion.choices[0].message.content = "The student's answer can be formalized as: This is the answer."
        mock_client.chat.completions.create.return_value = mock_completion
        
        response = client.post(
            f"/v1/questions/{question_id}/answers",
            json={
                "user_id": test_student,
                "payload": "answer",
                "use_ai": True
            }
        )
        
        data = response.json()
        assert data["processed_answer"] == "This is the answer."
    
    @patch('server.openai_client')
    def test_removes_formalized_answer_prefix(self, mock_client, client, test_class, test_student):
        """Test removal of 'Formalized answer:' prefix"""
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "Test question",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        mock_completion = MagicMock()
        mock_completion.choices = [MagicMock()]
        mock_completion.choices[0].message.content = "Formalized answer: Blue"
        mock_client.chat.completions.create.return_value = mock_completion
        
        response = client.post(
            f"/v1/questions/{question_id}/answers",
            json={
                "user_id": test_student,
                "payload": "blue",
                "use_ai": True
            }
        )
        
        data = response.json()
        assert data["processed_answer"] == "Blue"
    
    @patch('server.openai_client')
    def test_removes_answer_colon_prefix(self, mock_client, client, test_class, test_student):
        """Test removal of 'Answer:' prefix"""
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "Test question",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        mock_completion = MagicMock()
        mock_completion.choices = [MagicMock()]
        mock_completion.choices[0].message.content = "Answer: Tokyo"
        mock_client.chat.completions.create.return_value = mock_completion
        
        response = client.post(
            f"/v1/questions/{question_id}/answers",
            json={
                "user_id": test_student,
                "payload": "tokyo",
                "use_ai": True
            }
        )
        
        data = response.json()
        assert data["processed_answer"] == "Tokyo"
    
    @patch('server.openai_client')
    def test_preserves_text_without_prefix(self, mock_client, client, test_class, test_student):
        """Test that text without prefix is preserved as-is"""
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "Test question",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        mock_completion = MagicMock()
        mock_completion.choices = [MagicMock()]
        mock_completion.choices[0].message.content = "London is the capital of England."
        mock_client.chat.completions.create.return_value = mock_completion
        
        response = client.post(
            f"/v1/questions/{question_id}/answers",
            json={
                "user_id": test_student,
                "payload": "london",
                "use_ai": True
            }
        )
        
        data = response.json()
        assert data["processed_answer"] == "London is the capital of England."


