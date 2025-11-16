# Audio Storage Feature

## Overview

The system now stores original audio recordings for all voice interactions:
- Teacher voice questions
- Student voice answers
- Student voice questions to teacher

Audio files are saved in the `audio_storage/` directory and their paths are stored in the database.

## Database Schema

### Questions Table
```python
class Question(Base):
    # ... existing fields ...
    audio_path = Column(String)  # Path to original voice question audio
```

### Answers Table
```python
class Answer(Base):
    # ... existing fields ...
    audio_path = Column(String)  # Path to original voice answer audio
```

### StudentQuestions Table
```python
class StudentQuestion(Base):
    # ... existing fields ...
    audio_path = Column(String)  # Path to original student question audio
```

## Audio File Naming Convention

### Teacher Questions
```
question_{question_id}_{timestamp}.webm
Example: question_abc123_1699747200.webm
```

### Student Answers
```
answer_{question_id}_{user_id}_{timestamp}.webm
Example: answer_abc123_user456_1699747200000.webm
```

### Student Questions
```
student_question_{class_id}_{user_id}_{timestamp}.webm
Example: student_question_class789_user456_1699747200000.webm
```

## Storage Location

All audio files are stored in:
```
/audio_storage/
```

This directory is automatically created on server startup.

## API Endpoints

### Retrieve Audio File
```http
GET /v1/audio/{filename}
```

**Example:**
```bash
curl http://localhost:8000/v1/audio/question_abc123_1699747200.webm
```

**Response:**
- Content-Type: `audio/webm`
- Returns the audio file for playback

**Security:**
- Path traversal protection
- Only serves files from `audio_storage/` directory

## Workflow

### 1. Teacher Voice Question
```
1. Teacher records question
2. Audio sent to /v1/classes/{class_id}/questions/voice
3. Audio saved to: audio_storage/question_{id}_{timestamp}.webm
4. Whisper transcribes audio
5. ChatGPT formalizes text
6. Question saved with audio_path in database
7. Question broadcast to students with audio_path
```

### 2. Student Voice Answer
```
1. Student records answer
2. Audio sent to /v1/questions/{q_id}/answers/voice
3. Audio saved to: audio_storage/answer_{q_id}_{user_id}_{timestamp}.webm
4. Whisper transcribes audio
5. ChatGPT formalizes text (for short answers)
6. Answer saved with audio_path in database
7. Teacher can retrieve original audio
```

### 3. Student Voice Question
```
1. Student records question
2. Audio sent to /v1/classes/{class_id}/student-questions/voice
3. Audio saved to: audio_storage/student_question_{class_id}_{user_id}_{timestamp}.webm
4. Whisper transcribes audio
5. ChatGPT formalizes text
6. Question saved with audio_path in database
7. Teacher can retrieve original audio
```

## Retrieving Audio in Frontend

### Example: Play Teacher Voice Question
```javascript
// Get question data (includes audio_path)
const question = await fetch(`/v1/classes/${classId}/questions`).then(r => r.json());

// If question has audio
if (question.audio_path) {
    const filename = question.audio_path.split('/').pop();
    const audio = new Audio(`/v1/audio/${filename}`);
    audio.play();
}
```

### Example: Play Student Voice Answer
```javascript
// Get results (includes audio_path for each answer)
const results = await fetch(`/v1/questions/${questionId}/results`).then(r => r.json());

results.samples.forEach(answer => {
    if (answer.audio_path) {
        const filename = answer.audio_path.split('/').pop();
        // Create audio player
        const audio = new Audio(`/v1/audio/${filename}`);
        // Add play button or auto-play
    }
});
```

## Benefits

### 1. **Authentic Voice Preservation**
- Keep original pronunciation, tone, and emotion
- Useful for language learning contexts
- Preserve accent and speech patterns

### 2. **Evidence & Review**
- Teachers can review original audio if needed
- Verify transcription accuracy
- Resolve disputes about what was said

### 3. **Quality Control**
- Compare original audio vs AI transcription
- Identify transcription errors
- Improve system accuracy over time

### 4. **Accessibility**
- Students can replay questions they didn't understand
- Review their own answers
- Helps non-native speakers

### 5. **Data Analysis**
- Speech pattern analysis
- Engagement metrics (voice vs text usage)
- Transcription quality metrics

## Storage Management

### Current Implementation
- Audio files stored permanently
- No automatic cleanup
- Manual deletion if needed

### Future Enhancements
- Automatic cleanup after X days
- Configurable retention policy
- Compression for long-term storage
- Cloud storage integration (S3, etc.)

## Example Response with Audio

### Voice Question Response
```json
{
  "id": "abc123",
  "class_id": "class789",
  "type": "short",
  "text": "What is the capital of France?",
  "audio_path": "audio_storage/question_abc123_1699747200.webm",
  "is_active": true,
  "created_at": 1699747200.0
}
```

### Voice Answer Response
```json
{
  "ok": true,
  "processed_answer": "Paris is the capital of France.",
  "audio_path": "audio_storage/answer_abc123_user456_1699747200000.webm"
}
```

### Student Questions List
```json
[
  {
    "id": 1,
    "user_id": "user456",
    "user_name": "John Doe",
    "text": "Can you explain the homework?",
    "status": "pending",
    "created_at": 1699747200.0,
    "audio_path": "audio_storage/student_question_class789_user456_1699747200000.webm"
  }
]
```

## Technical Details

### Audio Format
- **Format:** WebM (Opus codec)
- **Typical Size:** ~10-50 KB per 10 seconds
- **Browser Support:** Chrome, Firefox, Edge, Safari (with polyfill)

### Error Handling
1. **Transcription Fails:** Audio file is deleted (no point keeping if unusable)
2. **Storage Fails:** Returns error, no database entry created
3. **File Not Found:** Returns 404 when retrieving audio

### Performance Considerations
- Audio files served directly (no processing)
- Minimal overhead for storage
- Consider CDN for production at scale

## Deployment Notes

### Production Checklist
- [ ] Backup `audio_storage/` directory regularly
- [ ] Set appropriate file permissions
- [ ] Consider storage limits and quotas
- [ ] Implement retention policy
- [ ] Monitor disk usage
- [ ] Consider cloud storage for scalability

### Environment Variables
No additional environment variables needed. Audio storage is always enabled when voice recording is used.

## Migration Note

**Important:** Existing databases need migration to add audio_path columns.

Run the server once to automatically create the new columns via SQLAlchemy's `Base.metadata.create_all()`.

Existing records will have `audio_path = NULL` (no audio available for historical data).
