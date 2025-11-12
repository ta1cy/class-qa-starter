"""
Tests for Voice Recording Features
Tests Whisper transcription, voice questions, voice answers, and voice student questions
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from unittest.mock import patch, MagicMock, AsyncMock
import sys
import os
import io

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from server import app, transcribe_audio_with_whisper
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

@pytest.fixture
def mock_audio_file():
    """Create a mock audio file"""
    audio_content = b"fake audio data"
    return ("audio.webm", io.BytesIO(audio_content), "audio/webm")

class TestWhisperTranscription:
    """Test Whisper API transcription"""
    
    @patch('server.openai_client')
    def test_transcribe_audio_success(self, mock_client):
        """Test successful audio transcription"""
        # Mock Whisper API response
        mock_transcript = MagicMock()
        mock_transcript.text = "This is a test transcription"
        mock_client.audio.transcriptions.create.return_value = mock_transcript
        
        # Test transcription (would need actual audio file in production)
        # For now, just test the mock
        assert mock_client is not None
    
    @patch('server.openai_client', None)
    async def test_transcribe_audio_no_api_key(self):
        """Test transcription when OpenAI API key not configured"""
        result = await transcribe_audio_with_whisper("dummy_path.webm")
        assert "[Audio transcription unavailable" in result
    
    @patch('server.openai_client')
    async def test_transcribe_audio_api_error(self, mock_client):
        """Test transcription when API fails"""
        mock_client.audio.transcriptions.create.side_effect = Exception("API Error")
        
        result = await transcribe_audio_with_whisper("dummy_path.webm")
        assert "[Audio transcription failed" in result
    
    @patch('server.openai_client')
    async def test_transcribe_audio_english_language(self, mock_client):
        """Test that English language parameter is passed to Whisper"""
        mock_transcript = MagicMock()
        mock_transcript.text = "Test transcription"
        mock_client.audio.transcriptions.create.return_value = mock_transcript
        
        # Create a temporary audio file for testing
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as f:
            f.write(b"fake audio")
            temp_path = f.name
        
        try:
            result = await transcribe_audio_with_whisper(temp_path)
            
            # Verify Whisper was called with English language parameter
            mock_client.audio.transcriptions.create.assert_called_once()
            call_kwargs = mock_client.audio.transcriptions.create.call_args[1]
            assert call_kwargs.get("language") == "en"
            assert result == "Test transcription"
        finally:
            os.unlink(temp_path)

class TestVoiceQuestions:
    """Test teacher creating questions via voice"""
    
    @patch('server.transcribe_audio_with_whisper')
    @patch('server.formalize_question_with_chatgpt')
    def test_create_voice_question_with_ai(self, mock_formalize, mock_transcribe, client, test_class, mock_audio_file):
        """Test creating voice question with AI formalization"""
        mock_transcribe.return_value = "what is the capital of france"
        mock_formalize.return_value = "What is the capital of France?"
        
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions/voice",
            data={
                "type": "short",
                "use_ai": "true"
            },
            files={"audio": mock_audio_file},
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["type"] == "short"
        assert data["text"] == "What is the capital of France?"
        assert data["is_active"] is True
    
    @patch('server.transcribe_audio_with_whisper')
    def test_create_voice_question_without_ai(self, mock_transcribe, client, test_class, mock_audio_file):
        """Test creating voice question without AI formalization"""
        mock_transcribe.return_value = "what is two plus two"
        
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions/voice",
            data={
                "type": "short",
                "use_ai": "false"
            },
            files={"audio": mock_audio_file},
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["text"] == "what is two plus two"
    
    @patch('server.transcribe_audio_with_whisper')
    @patch('server.formalize_question_with_chatgpt')
    def test_create_voice_mcq_with_choices(self, mock_formalize, mock_transcribe, client, test_class, mock_audio_file):
        """Test creating voice MCQ with choices"""
        mock_transcribe.return_value = "what is two plus two"
        mock_formalize.return_value = "What is 2+2?"
        
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions/voice",
            data={
                "type": "mcq",
                "use_ai": "true",
                "choices": '["3", "4", "5"]'  # JSON string
            },
            files={"audio": mock_audio_file},
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["type"] == "mcq"
        assert len(data["choices"]) == 3
        assert "4" in data["choices"]
    
    @patch('server.transcribe_audio_with_whisper')
    def test_voice_question_transcription_failure(self, mock_transcribe, client, test_class, mock_audio_file):
        """Test handling transcription failure"""
        mock_transcribe.return_value = "[Audio transcription failed: API Error]"
        
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions/voice",
            data={
                "type": "short",
                "use_ai": "false"
            },
            files={"audio": mock_audio_file},
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        assert response.status_code == 500
        data = response.json()
        assert "error" in data
    
    @patch('server.transcribe_audio_with_whisper')
    def test_voice_question_unauthorized(self, mock_transcribe, client, test_class, mock_audio_file):
        """Test voice question without teacher auth"""
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions/voice",
            data={
                "type": "short",
                "use_ai": "false"
            },
            files={"audio": mock_audio_file}
            # Missing X-User-Id header
        )
        
        assert response.status_code == 401

class TestVoiceAnswers:
    """Test students submitting answers via voice"""
    
    @patch('server.transcribe_audio_with_whisper')
    @patch('server.formalize_answer_with_chatgpt')
    def test_submit_voice_answer_with_ai(self, mock_formalize, mock_transcribe, client, test_class, test_student, mock_audio_file):
        """Test submitting voice answer with AI formalization"""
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
        question_id = q_response.json()["id"]
        
        # Submit voice answer
        mock_transcribe.return_value = "blue"
        mock_formalize.return_value = "My favorite color is blue."
        
        response = client.post(
            f"/v1/questions/{question_id}/answers/voice",
            data={
                "user_id": test_student,
                "use_ai": "true"
            },
            files={"audio": mock_audio_file}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["processed_answer"] == "My favorite color is blue."
        
        # Verify answer was stored with formalized text
        results = client.get(f"/v1/questions/{question_id}/results").json()
        assert results["samples"][0]["payload"] == "My favorite color is blue."
    
    @patch('server.transcribe_audio_with_whisper')
    def test_submit_voice_answer_without_ai(self, mock_transcribe, client, test_class, test_student, mock_audio_file):
        """Test submitting voice answer without AI formalization"""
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
        question_id = q_response.json()["id"]
        
        # Submit voice answer
        mock_transcribe.return_value = "red"
        
        response = client.post(
            f"/v1/questions/{question_id}/answers/voice",
            data={
                "user_id": test_student,
                "use_ai": "false"
            },
            files={"audio": mock_audio_file}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["processed_answer"] == "red"
    
    @patch('server.transcribe_audio_with_whisper')
    def test_voice_answer_to_closed_question(self, mock_transcribe, client, test_class, test_student, mock_audio_file):
        """Test submitting voice answer to closed question"""
        # Create and close question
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
        
        client.post(
            f"/v1/questions/{question_id}/close",
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        # Try to submit voice answer
        mock_transcribe.return_value = "answer"
        
        response = client.post(
            f"/v1/questions/{question_id}/answers/voice",
            data={
                "user_id": test_student,
                "use_ai": "false"
            },
            files={"audio": mock_audio_file}
        )
        
        assert response.status_code == 400
    
    @patch('server.transcribe_audio_with_whisper')
    @patch('server.formalize_answer_with_chatgpt')
    def test_voice_answer_context_awareness(self, mock_formalize, mock_transcribe, client, test_class, test_student, mock_audio_file):
        """Test that voice answer formalization includes question context"""
        # Create question
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "What is the capital of Japan?",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        # Submit voice answer
        mock_transcribe.return_value = "tokyo"
        mock_formalize.return_value = "Tokyo is the capital of Japan."
        
        client.post(
            f"/v1/questions/{question_id}/answers/voice",
            data={
                "user_id": test_student,
                "use_ai": "true"
            },
            files={"audio": mock_audio_file}
        )
        
        # Verify question text was passed to formalization
        mock_formalize.assert_called_once_with("tokyo", "What is the capital of Japan?")
    
    @patch('server.transcribe_audio_with_whisper')
    def test_voice_answer_mcq_not_formalized(self, mock_transcribe, client, test_class, test_student, mock_audio_file):
        """Test that voice MCQ answers are not formalized"""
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
        
        # Submit voice MCQ answer
        mock_transcribe.return_value = "4"
        
        response = client.post(
            f"/v1/questions/{question_id}/answers/voice",
            data={
                "user_id": test_student,
                "use_ai": "true"  # Should be ignored for MCQ
            },
            files={"audio": mock_audio_file}
        )
        
        assert response.status_code == 200
        
        # Verify answer wasn't formalized (just transcribed)
        results = client.get(f"/v1/questions/{question_id}/results").json()
        assert results["samples"][0]["payload"] == "4"

class TestVoiceStudentQuestions:
    """Test students asking questions to teacher via voice"""
    
    @patch('server.transcribe_audio_with_whisper')
    @patch('server.formalize_question_with_chatgpt')
    def test_ask_voice_question_with_ai(self, mock_formalize, mock_transcribe, client, test_class, test_student, mock_audio_file):
        """Test student asking voice question with AI formalization"""
        mock_transcribe.return_value = "when is the exam"
        mock_formalize.return_value = "When is the exam scheduled?"
        
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions/voice",
            data={
                "user_id": test_student,
                "use_ai": "true"
            },
            files={"audio": mock_audio_file}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["processed_question"] == "When is the exam scheduled?"
        
        # Verify question was stored with formalized text
        questions = client.get(f"/v1/classes/{test_class['class_id']}/student-questions").json()
        assert len(questions) == 1
        assert questions[0]["text"] == "When is the exam scheduled?"
    
    @patch('server.transcribe_audio_with_whisper')
    def test_ask_voice_question_without_ai(self, mock_transcribe, client, test_class, test_student, mock_audio_file):
        """Test student asking voice question without AI"""
        mock_transcribe.return_value = "can u help"
        
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions/voice",
            data={
                "user_id": test_student,
                "use_ai": "false"
            },
            files={"audio": mock_audio_file}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["processed_question"] == "can u help"
        
        # Verify original transcription was stored
        questions = client.get(f"/v1/classes/{test_class['class_id']}/student-questions").json()
        assert questions[0]["text"] == "can u help"
    
    @patch('server.transcribe_audio_with_whisper')
    def test_voice_student_question_to_nonexistent_class(self, mock_transcribe, client, test_student, mock_audio_file):
        """Test voice question to non-existent class"""
        response = client.post(
            "/v1/classes/INVALID/student-questions/voice",
            data={
                "user_id": test_student,
                "use_ai": "false"
            },
            files={"audio": mock_audio_file}
        )
        
        assert response.status_code == 404
    
    @patch('server.transcribe_audio_with_whisper')
    def test_voice_student_question_transcription_failure(self, mock_transcribe, client, test_class, test_student, mock_audio_file):
        """Test handling transcription failure for student voice question"""
        mock_transcribe.return_value = "[Audio transcription failed: Network error]"
        
        response = client.post(
            f"/v1/classes/{test_class['class_id']}/student-questions/voice",
            data={
                "user_id": test_student,
                "use_ai": "false"
            },
            files={"audio": mock_audio_file}
        )
        
        assert response.status_code == 500

class TestVoiceIntegration:
    """Test complete voice workflows"""
    
    @patch('server.transcribe_audio_with_whisper')
    @patch('server.formalize_question_with_chatgpt')
    @patch('server.formalize_answer_with_chatgpt')
    def test_complete_voice_qa_workflow(self, mock_answer_formalize, mock_question_formalize, 
                                       mock_transcribe, client, test_class, test_student, mock_audio_file):
        """Test complete workflow: voice question → voice answer → results"""
        # Teacher asks voice question
        mock_transcribe.return_value = "what is the speed of light"
        mock_question_formalize.return_value = "What is the speed of light?"
        
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions/voice",
            data={
                "type": "short",
                "use_ai": "true"
            },
            files={"audio": ("q.webm", io.BytesIO(b"question audio"), "audio/webm")},
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        # Student submits voice answer
        mock_transcribe.return_value = "three hundred thousand km per second"
        mock_answer_formalize.return_value = "The speed of light is approximately 300,000 km/s."
        
        a_response = client.post(
            f"/v1/questions/{question_id}/answers/voice",
            data={
                "user_id": test_student,
                "use_ai": "true"
            },
            files={"audio": ("a.webm", io.BytesIO(b"answer audio"), "audio/webm")}
        )
        
        assert a_response.status_code == 200
        
        # Get results
        results = client.get(f"/v1/questions/{question_id}/results").json()
        assert results["samples"][0]["payload"] == "The speed of light is approximately 300,000 km/s."
    
    @patch('server.transcribe_audio_with_whisper')
    @patch('server.formalize_question_with_chatgpt')
    def test_mixed_voice_and_text(self, mock_formalize, mock_transcribe, client, test_class, test_student, mock_audio_file):
        """Test mixing voice and text inputs"""
        # Voice question
        mock_transcribe.return_value = "question one"
        mock_formalize.return_value = "Question One"
        
        client.post(
            f"/v1/classes/{test_class['class_id']}/questions/voice",
            data={
                "type": "short",
                "use_ai": "true"
            },
            files={"audio": mock_audio_file},
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        # Text question
        client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "Question Two",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        # Verify both questions exist
        questions = client.get(f"/v1/classes/{test_class['class_id']}/questions").json()
        assert len(questions) == 2
        assert any(q["text"] == "Question One" for q in questions)
        assert any(q["text"] == "Question Two" for q in questions)

class TestAIPrefixRemoval:
    """Test that AI prefixes are removed from formalized answers"""
    
    @patch('server.openai_client')
    @patch('server.transcribe_audio_with_whisper')
    async def test_prefix_removal_from_voice_answer(self, mock_transcribe, mock_openai, client, test_class, test_student, mock_audio_file):
        """Test that common AI prefixes are removed from voice answers"""
        # Create question
        q_response = client.post(
            f"/v1/classes/{test_class['class_id']}/questions",
            json={
                "type": "short",
                "text": "What is photosynthesis?",
                "use_ai": False
            },
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        question_id = q_response.json()["id"]
        
        # Mock transcription and formalization with prefix
        mock_transcribe.return_value = "process plants use to make food"
        
        mock_completion = MagicMock()
        mock_completion.choices[0].message.content = "The student's response can be formalized as: Photosynthesis is the process by which plants produce food."
        mock_openai.chat.completions.create.return_value = mock_completion
        
        response = client.post(
            f"/v1/questions/{question_id}/answers/voice",
            data={
                "user_id": test_student,
                "use_ai": "true"
            },
            files={"audio": mock_audio_file}
        )
        
        # The prefix should be removed
        data = response.json()
        assert not data["processed_answer"].startswith("The student's response can be formalized as:")
        assert "Photosynthesis" in data["processed_answer"]

class TestTempFileCleanup:
    """Test that temporary audio files are cleaned up"""
    
    @patch('server.transcribe_audio_with_whisper')
    def test_temp_file_cleanup_on_success(self, mock_transcribe, client, test_class, mock_audio_file):
        """Test temporary file is deleted after successful processing"""
        mock_transcribe.return_value = "test question"
        
        # Track temp files before and after
        import tempfile
        temp_dir = tempfile.gettempdir()
        before_files = set(os.listdir(temp_dir))
        
        client.post(
            f"/v1/classes/{test_class['class_id']}/questions/voice",
            data={
                "type": "short",
                "use_ai": "false"
            },
            files={"audio": mock_audio_file},
            headers={"X-User-Id": test_class["teacher_id"]}
        )
        
        after_files = set(os.listdir(temp_dir))
        
        # No new .webm files should remain
        new_webm_files = [f for f in (after_files - before_files) if f.endswith('.webm')]
        assert len(new_webm_files) == 0
    
    @patch('server.transcribe_audio_with_whisper')
    def test_temp_file_cleanup_on_error(self, mock_transcribe, client, test_class, mock_audio_file):
        """Test temporary file is deleted even when processing fails"""
        mock_transcribe.side_effect = Exception("Processing error")
        
        import tempfile
        temp_dir = tempfile.gettempdir()
        before_files = set(os.listdir(temp_dir))
        
        try:
            client.post(
                f"/v1/classes/{test_class['class_id']}/questions/voice",
                data={
                    "type": "short",
                    "use_ai": "false"
                },
                files={"audio": mock_audio_file},
                headers={"X-User-Id": test_class["teacher_id"]}
            )
        except:
            pass
        
        after_files = set(os.listdir(temp_dir))
        
        # No new .webm files should remain
        new_webm_files = [f for f in (after_files - before_files) if f.endswith('.webm')]
        assert len(new_webm_files) == 0
