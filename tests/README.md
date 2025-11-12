# Test Suite for Class Q&A System

This directory contains comprehensive tests for all features of the classroom Q&A system.

## Test Files

### 1. `test_path1_teacher_qa.py`
Tests the primary Q&A flow where teachers broadcast questions and students respond.

**Test Coverage:**
- Class creation and student joining
- MCQ question creation, submission, and result aggregation
- Short answer question creation, submission, and results
- Question lifecycle (active → closed)
- Class-scoped endpoints (list classes, students, questions)
- Authorization and permission checks

**Key Test Classes:**
- `TestClassCreation`: Basic class setup
- `TestMCQFlow`: Multiple choice questions
- `TestShortAnswerFlow`: Short answer questions
- `TestQuestionLifecycle`: Question state management
- `TestClassEndpoints`: Class data retrieval

### 2. `test_path2_student_questions.py`
Tests the reverse flow where students ask questions to the teacher.

**Test Coverage:**
- Student question submission
- Multiple students asking questions concurrently
- Teacher viewing student questions in chronological order
- Question status updates (pending → answered/handled)
- Separation from Path 1 (different database tables)
- AI formalization for student questions
- Edge cases (empty text, long questions, special characters)

**Key Test Classes:**
- `TestStudentQuestionSubmission`: Question submission
- `TestTeacherViewingQuestions`: Teacher dashboard for student questions
- `TestQuestionStatus`: Status management
- `TestSeparationFromPath1`: Verify independence from teacher Q&A
- `TestEdgeCases`: Edge case handling
- `TestAIFormalizationForStudentQuestions`: AI processing

### 3. `test_ai_integration.py`
Tests AI features including ChatGPT formalization and context-aware processing.

**Test Coverage:**
- Question formalization with AI (translate, shorten, improve)
- Answer formalization with question context awareness
- AI toggle (enable/disable per request)
- MCQ answers skip AI processing
- Graceful fallback when AI fails
- Processed answer feedback to students
- AI prefix removal ("The student's response can be formalized as:", etc.)

**Key Test Classes:**
- `TestQuestionFormalization`: AI processing for teacher questions
- `TestAnswerFormalization`: AI processing for student answers
- `TestAIFallback`: Error handling
- `TestProcessedAnswerFeedback`: Student feedback
- `TestAIPrefixRemoval`: Removing common AI prefixes

### 4. `test_voice_features.py` (NEW)
Tests voice recording features using Whisper API for transcription.

**Test Coverage:**
- Whisper API transcription with English language parameter
- Voice question creation (teacher)
- Voice answer submission (student)
- Voice student questions to teacher
- AI formalization of transcribed text
- Error handling (transcription failures, closed questions)
- Temporary file cleanup
- Mixed voice and text inputs
- Complete voice workflows (voice question → voice answer → results)

**Key Test Classes:**
- `TestWhisperTranscription`: Whisper API integration
- `TestVoiceQuestions`: Teacher voice questions
- `TestVoiceAnswers`: Student voice answers
- `TestVoiceStudentQuestions`: Student voice questions to teacher
- `TestVoiceIntegration`: End-to-end voice workflows
- `TestAIPrefixRemoval`: Prefix removal for voice inputs
- `TestTempFileCleanup`: Resource management

## Running Tests

### Run all tests
```bash
pytest tests/
```

### Run specific test file
```bash
pytest tests/test_voice_features.py
```

### Run specific test class
```bash
pytest tests/test_voice_features.py::TestWhisperTranscription
```

### Run specific test
```bash
pytest tests/test_voice_features.py::TestWhisperTranscription::test_transcribe_audio_english_language
```

### Run with verbose output
```bash
pytest tests/ -v
```

### Run with coverage report
```bash
pytest tests/ --cov=server --cov-report=html
```

## Test Database

Tests use a separate SQLite database (`test_qa.db`) that is:
- Created fresh before each test
- Destroyed after each test
- Never affects production data

## Mocking Strategy

### OpenAI API Mocking
All tests mock OpenAI API calls to avoid:
- Real API costs
- Network dependencies
- Rate limiting
- Slow test execution

**Mocked Components:**
- `openai_client.chat.completions.create` (ChatGPT formalization)
- `openai_client.audio.transcriptions.create` (Whisper transcription)
- Helper functions: `formalize_question_with_chatgpt`, `formalize_answer_with_chatgpt`, `transcribe_audio_with_whisper`

### Audio File Mocking
Voice tests use mock audio files:
```python
audio_content = b"fake audio data"
mock_audio_file = ("audio.webm", io.BytesIO(audio_content), "audio/webm")
```

## New Features Tested

### Voice Recording (Complete)
✅ Teacher voice questions  
✅ Student voice answers  
✅ Student voice questions to teacher  
✅ Whisper transcription with English language parameter  
✅ AI formalization of transcribed text  
✅ Temporary file cleanup  

### AI Integration (Complete)
✅ Question formalization and translation  
✅ Answer formalization with question context  
✅ AI prefix removal  
✅ AI enable/disable toggle  
✅ Graceful fallback on errors  

### Student Questions System (Complete)
✅ Separate from teacher Q&A (Path 2)  
✅ Chronological ordering  
✅ Status management (pending/handled)  
✅ Real-time updates  
✅ AI formalization  

## Test Statistics

- **Total Test Files**: 4
- **Total Test Classes**: ~25
- **Total Test Cases**: ~100+
- **Code Coverage**: Covers all major endpoints and features

## CI/CD Integration

These tests are designed to run in CI/CD pipelines:
- No external dependencies (all APIs mocked)
- Fast execution (< 10 seconds for full suite)
- Deterministic results (no network or timing issues)
- Comprehensive coverage (all features tested)

## Adding New Tests

When adding new features:

1. **Choose the right file**:
   - Path 1 (Teacher Q&A) → `test_path1_teacher_qa.py`
   - Path 2 (Student Questions) → `test_path2_student_questions.py`
   - AI Features → `test_ai_integration.py`
   - Voice Features → `test_voice_features.py`

2. **Follow the pattern**:
   - Use fixtures for setup (`test_class`, `test_student`)
   - Mock external APIs
   - Test both success and error cases
   - Test with AI enabled and disabled

3. **Test these aspects**:
   - Happy path (feature works as expected)
   - Error cases (invalid input, missing data)
   - Edge cases (empty strings, very long input)
   - Authorization (correct user permissions)
   - Integration (feature works with other features)

## Example Test

```python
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
    assert data["text"] == "What is the capital of France?"
```

## Troubleshooting

### Tests fail with "db is possibly unbound"
Ensure `override_get_db` initializes `db` before the try block:
```python
def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
```

### Tests fail with "MagicMock not defined"
Import `MagicMock` from `unittest.mock`:
```python
from unittest.mock import patch, AsyncMock, MagicMock
```

### Tests fail with import errors
Ensure the parent directory is in the path:
```python
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
```

## Future Test Enhancements

- [ ] WebSocket real-time update tests
- [ ] Performance tests (load testing)
- [ ] Integration tests with real OpenAI API (optional)
- [ ] End-to-end UI tests with Selenium
- [ ] Database migration tests
