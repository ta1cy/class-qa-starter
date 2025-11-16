# Console.py - Interactive CLI Command Reference

## Overview

`console.py` is an interactive command-line interface (CLI) for managing and monitoring the classroom Q&A system. It provides real-time access to classes, questions, answers, and student interactions without needing a web browser.

## Starting the Console

```bash
python console.py
# or with virtual environment:
.venv/bin/python console.py
```

**Prerequisites:**
- Server must be running on port 8000
- Start server first: `python server.py`

Once started, you'll see the interactive prompt:
```
Welcome to the Class Q&A Console. Type help or ? to list commands.

(qa) 
```

---

## Available Commands

### `classes`
Lists all classes with complete system hierarchy.

**Syntax:**
```
classes
```

**Output Includes:**
- Class name, ID, and join code
- Teacher name and ID
- All enrolled students (sorted alphabetically)
  - Student names and IDs
  - External student numbers (if provided)
- All questions in the class
  - Status (ACTIVE/CLOSED)
  - Type (MCQ/SHORT)
  - Question text
  - Creation timestamps
  - Multiple choice options (for MCQ)

**Example:**
```
(qa) classes
```

**Sample Output:**
```
Classes:
================================================================================
1. Class: Math 101  [ID: abc123]  Join: abc123
   Teacher: Dr. Smith (teacher-uuid-123)
   Students (3):
     - Alice Johnson (12345) [student-uuid-1]
     - Bob Chen (12346) [student-uuid-2]
     - Charlie Davis [student-uuid-3]
   Questions (2):
     - [ACTIVE] SHORT  What is 2+2?  (ID: q123)
       Created: 2025-11-11 10:30:00
     - [CLOSED] MCQ  What is the capital of France?  (ID: q124)
       Created: 2025-11-11 10:35:00
       Choices: Paris, London, Berlin, Madrid
--------------------------------------------------------------------------------
```

**Use Case:** Get complete overview of entire system

---

### `list`
Lists all questions across all classes.

**Syntax:**
```
list
```

**Output Includes:**
- Question ID
- Status (ACTIVE/CLOSED)
- Type (MCQ/SHORT)
- Question text
- Multiple choice options (for MCQ)
- Creation timestamp

**Example:**
```
(qa) list
```

**Sample Output:**
```
Questions:
--------------------------------------------------------------------------------
ID: q123abc [ACTIVE]
Type: SHORT
Text: What is the capital of France?
Created: 2025-11-11 10:30:45
--------------------------------------------------------------------------------
ID: q456def [CLOSED]
Type: MCQ
Text: Which is a prime number?
Choices: 4, 7, 8, 9
Created: 2025-11-11 10:25:30
--------------------------------------------------------------------------------
```

**Use Case:** Quick overview of all questions in the system

---

### `cquestions`
Lists all questions for a specific class.

**Syntax:**
```
cquestions CLASS_ID
```

**Parameters:**
- `CLASS_ID` - The unique identifier of the class

**Example:**
```
(qa) cquestions abc123
```

**Output:** Same format as `list` command but filtered to one class

**Use Case:** Review all questions asked in a particular class

---

### `cstudents`
Lists all students enrolled in a specific class.

**Syntax:**
```
cstudents CLASS_ID
```

**Parameters:**
- `CLASS_ID` - The unique identifier of the class

**Output Includes:**
- Student name
- External student ID (if provided)
- Internal user ID

**Example:**
```
(qa) cstudents abc123
```

**Sample Output:**
```
Students in class abc123:
--------------------------------------------------------------------------------
- Alice Johnson (12345) [student-uuid-abc]
- Bob Chen (12346) [student-uuid-def]
- Charlie Davis [student-uuid-ghi]
```

**Use Case:** Check class roster and enrollment

---

### `squestions`
Lists questions **FROM students TO teacher** (student-initiated questions).

**Syntax:**
```
squestions CLASS_ID
```

**Parameters:**
- `CLASS_ID` - The unique identifier of the class

**Output Includes:**
- Question ID
- Status with icon:
  - ⏳ = Pending (not yet answered)
  - ✓ = Answered
- Student name and user ID
- Question text
- Timestamp when asked

**Example:**
```
(qa) squestions abc123
```

**Sample Output:**
```
Student Questions for Class abc123:
================================================================================
(These are questions FROM students TO teacher, separate from teacher Q&A)
================================================================================

⏳ Question ID: 42 [PENDING]
Student: Alice Johnson (student-uuid-abc)
Asked: 2025-11-11 10:45:30
Question:
  Can you explain the homework assignment in more detail?
--------------------------------------------------------------------------------

✓ Question ID: 41 [ANSWERED]
Student: Bob Chen (student-uuid-def)
Asked: 2025-11-11 10:42:15
Question:
  When is the next exam?
--------------------------------------------------------------------------------

Total: 2 student questions
```

**Note:** This is different from teacher-created Q&A questions. These are questions students ask the teacher during class.

**Use Case:** Monitor student questions that need teacher response

---

### `view`
Shows detailed information about a specific question and all its answers.

**Syntax:**
```
view QUESTION_ID
```

**Parameters:**
- `QUESTION_ID` - The unique identifier of the question

**For MCQ Questions, Output Includes:**
- Question details (ID, status, type, text)
- Vote counts for each choice
- Percentage distribution
- Sample answers (first 30) showing:
  - Student name
  - Response time (how long after question was posted)
  - Their choice
  - Answer timestamp

**For Short Answer Questions, Output Includes:**
- Question details
- All answers (first 30) showing:
  - Student name
  - Response time
  - Full answer text (wrapped for readability)
  - Answer timestamp
- Total response count

**Example:**
```
(qa) view q123abc
```

**Sample Output (MCQ):**
```
Question Details:
================================================================================
ID: q123abc [CLOSED]
Type: MCQ
Text: What is the capital of France?

Results:
Paris: 25 (83%)
London: 3 (10%)
Berlin: 2 (7%)
Madrid: 0 (0%)

Sample Answers (first 30):
--------------------------------------------------------------------------------
Student: Alice Johnson
Response time: 5s
Choice: Paris
Answered at: 2025-11-11 10:30:50
--------------------------------------------------------------------------------
Student: Bob Chen
Response time: 12s
Choice: Paris
Answered at: 2025-11-11 10:30:57
--------------------------------------------------------------------------------
```

**Sample Output (Short Answer):**
```
Question Details:
================================================================================
ID: q456def [CLOSED]
Type: SHORT
Text: Explain photosynthesis in your own words.

Answers:
--------------------------------------------------------------------------------
Student: Alice Johnson
Response time: 2m 30s
Answer:
  Photosynthesis is the process by which plants convert sunlight into energy.
  They use chlorophyll to absorb light and produce glucose from carbon dioxide
  and water.
--------------------------------------------------------------------------------
Student: Bob Chen
Response time: 3m 15s
Answer:
  Plants make food using sunlight, water, and CO2.
--------------------------------------------------------------------------------

Total responses: 25
```

**Use Case:** Analyze question results and student responses in detail

---

### `search`
Search and filter answers to a specific question.

**Syntax:**
```
search QUESTION_ID [student NAME] [after TIME] [before TIME]
```

**Parameters:**
- `QUESTION_ID` - The unique identifier of the question (required)
- `student NAME` - Filter by student name (optional, case-insensitive partial match)
- `after "YYYY-MM-DD HH:MM:SS"` - Show answers after this time (optional)
- `before "YYYY-MM-DD HH:MM:SS"` - Show answers before this time (optional)

**Time Format:** `YYYY-MM-DD HH:MM:SS` (e.g., `2025-11-11 10:30:00`)

**Examples:**

1. All answers to a question:
```
(qa) search q123abc
```

2. Answers from students named "John":
```
(qa) search q123abc student John
```

3. Answers after a specific time:
```
(qa) search q123abc after "2025-11-11 10:00:00"
```

4. Answers from John after specific time:
```
(qa) search q123abc student John after "2025-11-11 10:00:00"
```

5. Answers within a time range:
```
(qa) search q123abc after "2025-11-11 10:00:00" before "2025-11-11 12:00:00"
```

6. Complex filter:
```
(qa) search q123abc student Alice after "2025-11-11 09:00:00" before "2025-11-11 11:00:00"
```

**Sample Output:**
```
Search results for question q123abc:
================================================================================
Question: What is the capital of France?
--------------------------------------------------------------------------------
Student: Alice Johnson
Time: 2025-11-11 10:30:50
Response time: 5s
Answer:
  Paris
--------------------------------------------------------------------------------
Student: John Smith
Time: 2025-11-11 10:31:05
Response time: 20s
Answer:
  Paris is the capital
--------------------------------------------------------------------------------

Found 2 matching answers
```

**Use Case:** Find specific students' answers or answers in a time window

---

### `help` or `?`
Shows help information for commands.

**Syntax:**
```
help
?
help COMMAND
```

**Examples:**
```
(qa) help              # Show all commands
(qa) ?                 # Same as help
(qa) help view         # Help for specific command
(qa) help search       # Search command syntax
```

**Output:** Command descriptions and usage examples

**Use Case:** Quick reference for command syntax

---

### `quit` or `exit`
Exits the console application.

**Syntax:**
```
quit
exit
```

**Alternative:** Press `Ctrl+C` to exit immediately

**Example:**
```
(qa) quit
Goodbye!
```

---

## Output Format Features

### Timestamps
All timestamps are displayed in readable format:
- Format: `YYYY-MM-DD HH:MM:SS`
- Example: `2025-11-11 10:30:45`

### Response Time Display
Time durations are shown in human-readable format:
- Under 1 minute: `45s`
- 1-60 minutes: `2m 30s`
- Over 1 hour: `1h 15m`

### Text Wrapping
Long answer text is automatically wrapped:
- Width: 76 characters
- Proper indentation maintained
- Readable formatting

### Status Indicators
- **ACTIVE** - Question is open and accepting answers
- **CLOSED** - Question has been closed by teacher
- **⏳** - Student question is pending (not yet answered)
- **✓** - Student question has been answered

### Sorting
Data is sorted for consistency:
- **Classes:** Alphabetical by name
- **Students:** Alphabetical by name
- **Questions:** Chronological (oldest first)
- **Answers:** Chronological (oldest first)

---

## Common Workflows

### 1. Check System Status
```
(qa) classes
```
See all classes, students, and questions at once.

---

### 2. Review Question Results
```
(qa) view q123abc
```
See all answers and statistics for a specific question.

---

### 3. Find Specific Student's Work
```
(qa) search q123abc student "Alice Johnson"
```
See how a particular student answered.

---

### 4. Monitor Student Questions
```
(qa) squestions class789
```
Check what questions students have asked that need responses.

---

### 5. Audit Class Activity
```
(qa) cquestions class789
(qa) cstudents class789
```
Review all questions and enrolled students in a class.

---

### 6. Time-Based Analysis
```
(qa) search q123abc after "2025-11-11 10:00:00" before "2025-11-11 10:05:00"
```
See who answered during the first 5 minutes.

---

## Interactive Features

### Command History
- Use **↑** (up arrow) to recall previous commands
- Use **↓** (down arrow) to navigate command history
- Powered by Python's `readline` module

### Empty Line Behavior
- Pressing Enter on empty line does nothing
- Does not repeat last command (unlike some shells)

### Error Handling
- Invalid commands show helpful error message
- Missing parameters prompt for required information
- Connection errors suggest checking server status

### Keyboard Shortcuts
- **Ctrl+C** - Exit immediately
- **Ctrl+D** - Exit (Unix/Mac)
- **↑/↓** - Navigate command history
- **Ctrl+A** - Move to start of line
- **Ctrl+E** - Move to end of line
- **Ctrl+K** - Delete to end of line
- **Ctrl+U** - Delete entire line

---

## Configuration

### Server Connection
The console connects to:
```python
BASE_URL = "http://127.0.0.1:8000"
```

To change the server address, edit `console.py`:
```python
BASE_URL = "http://your-server:8000"
```

---

## Troubleshooting

### Error: "Connection refused"
**Problem:** Cannot connect to server

**Solution:**
```bash
# Start the server first
python server.py

# Verify server is running
curl http://localhost:8000/v1/classes
```

---

### Error: No data showing
**Problem:** Commands return empty results

**Solutions:**
```bash
# 1. Check if server has data
sqlite3 qa.db "SELECT COUNT(*) FROM classes;"

# 2. Verify server is running
curl http://localhost:8000/v1/classes

# 3. Create test data via web interface
# Open: http://localhost:8000/static/teacher.html
```

---

### Error: "Module not found"
**Problem:** Missing Python dependencies

**Solution:**
```bash
# Install requirements
pip install -r requirements.txt

# Or install specific packages
pip install requests
```

---

### Command not working
**Problem:** Console.py won't start

**Solutions:**
```bash
# Make executable (Unix/Mac)
chmod +x console.py
./console.py

# Or run with Python explicitly
python console.py
.venv/bin/python console.py
```

---

### Garbled output or encoding issues
**Problem:** Special characters not displaying correctly

**Solution:**
```bash
# Set UTF-8 encoding in terminal
export LANG=en_US.UTF-8
export LC_ALL=en_US.UTF-8

# Then restart console
python console.py
```

---

## Tips and Best Practices

### 1. Keep Server Running
Always start the server before using the console:
```bash
# Terminal 1: Start server
python server.py

# Terminal 2: Use console
python console.py
```

---

### 2. Use Tab Completion
Some terminals support tab completion - start typing a command and press Tab.

---

### 3. Viewing Long Output
For classes with many questions/students:
- Output scrolls in terminal
- Use terminal's scrollback (Shift+PageUp/PageDown)
- Or redirect to file:
```bash
python console.py < commands.txt > output.txt
```

---

### 4. Quick Question Review
Use `classes` first to see question IDs, then `view` for details:
```
(qa) classes           # See question IDs
(qa) view q123abc      # View specific question
```

---

### 5. Monitoring During Class
Keep console open during class to monitor:
- Student questions (`squestions`)
- Answer progress (`view`)
- New enrollments (`cstudents`)

---

### 6. Batch Commands
Create a file with commands for repeated workflows:
```bash
# commands.txt
classes
squestions abc123
view q123
quit

# Run automatically
python console.py < commands.txt
```

---

## API Endpoints Used

The console interacts with these server endpoints:

| Command | Endpoint | Method |
|---------|----------|--------|
| `classes` | `/v1/classes` | GET |
| `classes` | `/v1/classes/{id}/students` | GET |
| `classes` | `/v1/classes/{id}/questions` | GET |
| `list` | `/v1/questions` | GET |
| `cquestions` | `/v1/classes/{id}/questions` | GET |
| `cstudents` | `/v1/classes/{id}/students` | GET |
| `squestions` | `/v1/classes/{id}/student-questions` | GET |
| `view` | `/v1/questions/{id}` | GET |
| `view` | `/v1/questions/{id}/results` | GET |
| `search` | `/v1/questions/{id}/results` | GET |

---

## Exit Strategies

### Normal Exit
```
(qa) quit
Goodbye!
```

### Quick Exit
Press `Ctrl+C` at any time:
```
(qa) ^C
Goodbye!
```

### Force Exit
If frozen, press `Ctrl+C` multiple times or close terminal window.

---

## Example Session

Here's a typical console session:

```bash
$ python console.py
Welcome to the Class Q&A Console. Type help or ? to list commands.

(qa) classes
Classes:
================================================================================
1. Class: Physics 101  [ID: abc123]  Join: abc123
   Teacher: Dr. Smith (teacher-uuid-123)
   Students (15):
     - Alice Johnson (12345) [student-uuid-1]
     - Bob Chen (12346) [student-uuid-2]
     ...
   Questions (3):
     - [ACTIVE] MCQ  What is Newton's first law?  (ID: q101)
     - [CLOSED] SHORT  Explain gravity  (ID: q102)
     ...
--------------------------------------------------------------------------------

(qa) view q101

Question Details:
================================================================================
ID: q101 [ACTIVE]
Type: MCQ
Text: What is Newton's first law?

Results:
An object in motion stays in motion: 12 (80%)
Force equals mass times acceleration: 2 (13%)
Every action has an equal reaction: 1 (7%)

Total responses: 15

(qa) search q101 student Alice

Search results for question q101:
================================================================================
Student: Alice Johnson
Time: 2025-11-11 10:30:45
Response time: 8s
Answer:
  An object in motion stays in motion
--------------------------------------------------------------------------------

Found 1 matching answers

(qa) squestions abc123

Student Questions for Class abc123:
================================================================================
⏳ Question ID: 15 [PENDING]
Student: Bob Chen (student-uuid-2)
Asked: 2025-11-11 10:45:00
Question:
  Will this be on the exam?
--------------------------------------------------------------------------------

Total: 1 student questions

(qa) quit
Goodbye!
```

---

## Summary

The console.py tool provides:
- ✅ Complete system monitoring
- ✅ Real-time data access
- ✅ Flexible search and filtering
- ✅ Student engagement tracking
- ✅ Question result analysis
- ✅ No web browser required
- ✅ Scriptable for automation

Perfect for teachers and administrators who prefer command-line tools or need to quickly check system status without opening a web interface.
