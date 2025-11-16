#!/usr/bin/env python3
import requests
import json
from datetime import datetime
import textwrap
import cmd
import sys
import readline  # For command history
import subprocess
import os
import platform
import warnings

# Suppress OpenSSL warning
warnings.filterwarnings('ignore', message='urllib3 v2 only supports OpenSSL 1.1.1+')

BASE_URL = "http://127.0.0.1:8000"

def format_timestamp(ts):
    return datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M:%S')

def format_duration(seconds):
    if seconds < 60:
        return f"{round(seconds)}s"
    elif seconds < 3600:
        mins = int(seconds / 60)
        secs = round(seconds % 60)
        return f"{mins}m {secs}s"
    else:
        hours = int(seconds / 3600)
        mins = int((seconds % 3600) / 60)
        return f"{hours}h {mins}m"

def list_questions():
    """List all questions with basic info"""
    try:
        # Using the results endpoint since we don't have a dedicated list endpoint
        questions = requests.get(f"{BASE_URL}/v1/questions").json()
        
        print("\nQuestions:")
        print("-" * 80)
        for q in questions:
            status = "ACTIVE" if q["is_active"] else "CLOSED"
            print(f"ID: {q['id']} [{status}]")
            print(f"Type: {q['type'].upper()}")
            print(f"Text: {q['text']}")
            if q["type"] == "mcq":
                print(f"Choices: {', '.join(q['choices'])}")
            print(f"Created: {format_timestamp(q['created_at'])}")
            print("-" * 80)
    except Exception as e:
        print(f"Error listing questions: {e}")

def list_classes():
    """List all classes top-down: class -> teacher -> students -> questions"""
    try:
        classes = requests.get(f"{BASE_URL}/v1/classes").json()
        # Sort classes by name for consistent top-down output
        classes = sorted(classes, key=lambda c: (c.get('name') or '').lower())

        print("\nClasses:")
        print("=" * 80)
        if not classes:
            print("(none)")
            return

        for idx, c in enumerate(classes, start=1):
            teacher = c.get("teacher") or {}
            class_id = c["id"]
            print(f"{idx}. Class: {c['name']}  [ID: {class_id}]  Join: {c.get('join_code','')}")
            print(f"   Teacher: {teacher.get('name','?')} ({teacher.get('id','')})")

            # Students (fetch and print)
            try:
                students = requests.get(f"{BASE_URL}/v1/classes/{class_id}/students").json()
            except Exception as e:
                print(f"   Error fetching students: {e}")
                students = []
            students = sorted(students, key=lambda s: (s.get('name') or '').lower())
            print(f"   Students ({len(students)}):")
            if students:
                for s in students:
                    sid = f" ({s['student_id']})" if s.get('student_id') else ""
                    print(f"     - {s['name']}{sid} [{s['id']}]")
            else:
                print("     (none)")

            # Questions (fetch and print)
            try:
                questions = requests.get(f"{BASE_URL}/v1/classes/{class_id}/questions").json()
            except Exception as e:
                print(f"   Error fetching questions: {e}")
                questions = []
            print(f"   Questions ({len(questions)}):")
            if questions:
                for q in questions:
                    status = "ACTIVE" if q.get("is_active") else "CLOSED"
                    print(f"     - [{status}] {q['type'].upper()}  {q['text']}  (ID: {q['id']})")
                    print(f"       Created: {format_timestamp(q['created_at'])}")
                    if q.get("type") == "mcq" and q.get("choices"):
                        print(f"       Choices: {', '.join(q['choices'])}")
            else:
                print("     (none)")

            print("-" * 80)
    except Exception as e:
        print(f"Error listing classes: {e}")

def list_class_questions(class_id):
    """List questions for a specific class"""
    try:
        questions = requests.get(f"{BASE_URL}/v1/classes/{class_id}/questions").json()
        print(f"\nQuestions for class {class_id}:")
        print("-" * 80)
        for q in questions:
            status = "ACTIVE" if q["is_active"] else "CLOSED"
            print(f"ID: {q['id']} [{status}]")
            print(f"Type: {q['type'].upper()}")
            print(f"Text: {q['text']}")
            if q["type"] == "mcq":
                print(f"Choices: {', '.join(q['choices'])}")
            print(f"Created: {format_timestamp(q['created_at'])}")
            print("-" * 80)
    except Exception as e:
        print(f"Error listing class questions: {e}")

def list_class_students(class_id):
    """List students for a specific class"""
    try:
        students = requests.get(f"{BASE_URL}/v1/classes/{class_id}/students").json()
        print(f"\nStudents in class {class_id}:")
        print("-" * 80)
        for s in students:
            sid = f" ({s['student_id']})" if s.get('student_id') else ""
            print(f"- {s['name']}{sid} [{s['id']}]")
        if not students:
            print("(none)")
    except Exception as e:
        print(f"Error listing class students: {e}")

def view_question(q_id):
    """View detailed information about a specific question and its answers"""
    try:
        # Get question details
        question = requests.get(f"{BASE_URL}/v1/questions/{q_id}").json()
        results = requests.get(f"{BASE_URL}/v1/questions/{q_id}/results").json()
        
        print("\nQuestion Details:")
        print("=" * 80)
        status = "ACTIVE" if question["is_active"] else "CLOSED"
        print(f"ID: {question['id']} [{status}]")
        print(f"Type: {question['type'].upper()}")
        print(f"Text: {question['text']}")
        
        # Show audio info if available
        if question.get("audio_path"):
            audio_filename = question["audio_path"].split('/')[-1]
            print(f"🎤 Voice Recording: {audio_filename}")
        if question["type"] == "mcq":
            print("\nResults:")
            for choice, count in results["counts"].items():
                pct = round(100 * count / results["total"]) if results["total"] else 0
                print(f"{choice}: {count} ({pct}%)")
            # Show sample answers with student names and timestamps
            samples = results.get("samples", [])
            if samples:
                print("\nSample Answers (first 30):")
                print("-" * 80)
                for ans in samples:
                    name = ans.get("user_name") or "Anonymous"
                    duration = format_duration(ans["answered_at"] - question["created_at"])
                    print(f"Student: {name}")
                    print(f"Response time: {duration}")
                    print(f"Choice: {ans['payload']}")
                    print(f"Answered at: {format_timestamp(ans['answered_at'])}")
                    print("-" * 80)
        else:
            print("\nAnswers:")
            print("-" * 80)
            for answer in results.get("samples", []):
                name = answer.get("user_name") or "Anonymous"
                duration = format_duration(answer["answered_at"] - question["created_at"])
                print(f"Student: {name}")
                print(f"Response time: {duration}")
                wrapped_answer = textwrap.fill(str(answer["payload"]), width=76, initial_indent="  ", subsequent_indent="  ")
                print(f"Answer:\n{wrapped_answer}")
                print("-" * 80)
            
            print(f"\nTotal responses: {results['total']}")
    except Exception as e:
        print(f"Error viewing question {q_id}: {e}")

def search_answers(q_id=None, student_name=None, min_time=None, max_time=None):
    """Search answers with various filters"""
    try:
        if q_id:
            results = requests.get(f"{BASE_URL}/v1/questions/{q_id}/results").json()
            question = requests.get(f"{BASE_URL}/v1/questions/{q_id}").json()
            
            # Filter and display answers
            filtered_answers = []
            for answer in results.get("samples", []):
                name = answer.get("user_name") or "Anonymous"
                
                # Apply filters
                if student_name and student_name.lower() not in name.lower():
                    continue
                    
                timestamp = answer["answered_at"]
                if min_time and timestamp < min_time:
                    continue
                if max_time and timestamp > max_time:
                    continue
                    
                filtered_answers.append({
                    "name": name,
                    "answer": answer["payload"],
                    "timestamp": timestamp,
                    "duration": answer["answered_at"] - question["created_at"]
                })
            
            # Display results
            print(f"\nSearch results for question {q_id}:")
            print("=" * 80)
            print(f"Question: {question['text']}")
            print("-" * 80)
            
            for answer in filtered_answers:
                print(f"Student: {answer['name']}")
                print(f"Time: {format_timestamp(answer['timestamp'])}")
                print(f"Response time: {format_duration(answer['duration'])}")
                wrapped_answer = textwrap.fill(str(answer["answer"]), width=76, initial_indent="  ", subsequent_indent="  ")
                print(f"Answer:\n{wrapped_answer}")
                print("-" * 80)
                
            print(f"\nFound {len(filtered_answers)} matching answers")
    except Exception as e:
        print(f"Error searching answers: {e}")

def list_student_questions(class_id=None):
    """List student questions (questions asked BY students TO teacher)"""
    try:
        if class_id:
            # List questions for a specific class
            questions = requests.get(f"{BASE_URL}/v1/classes/{class_id}/student-questions").json()
            print(f"\nStudent Questions for Class {class_id}:")
        else:
            # We don't have a global endpoint, so show usage
            print("Usage: squestions CLASS_ID")
            print("Example: squestions abc123")
            return
        
        print("=" * 80)
        print("(These are questions FROM students TO teacher, separate from teacher Q&A)")
        print("=" * 80)
        
        if not questions:
            print("No student questions yet.")
            return
        
        for sq in questions:
            status_symbol = "⏳" if sq["status"] == "pending" else "✓"
            print(f"\n{status_symbol} Question ID: {sq['id']} [{sq['status'].upper()}]")
            print(f"Student: {sq['user_name']} ({sq['user_id']})")
            print(f"Asked: {format_timestamp(sq['created_at'])}")
            
            # Show audio info if available
            if sq.get("audio_path"):
                audio_filename = sq["audio_path"].split('/')[-1]
                print(f"🎤 Voice Recording: {audio_filename}")
            
            wrapped_text = textwrap.fill(sq['text'], width=76, initial_indent="  ", subsequent_indent="  ")
            print(f"Question:\n{wrapped_text}")
            print("-" * 80)
        
        print(f"\nTotal: {len(questions)} student questions")
    except Exception as e:
        print(f"Error listing student questions: {e}")

def play_audio(filename):
    """Play an audio file from the server"""
    temp_path = None
    try:
        # Download the audio file
        response = requests.get(f"{BASE_URL}/v1/audio/{filename}")
        if response.status_code == 404:
            print(f"Audio file not found: {filename}")
            return
        if response.status_code != 200:
            print(f"Error fetching audio: {response.status_code}")
            return
        
        # Save to temporary file
        temp_path = f"/tmp/{filename}"
        with open(temp_path, "wb") as f:
            f.write(response.content)
        
        print(f"Playing: {filename}")
        print(f"Audio file saved to: {temp_path}")
        
        # Play based on platform
        system = platform.system()
        if system == "Darwin":  # macOS
            # Try ffplay first (best for WebM)
            try:
                result = subprocess.run(["ffplay", "-nodisp", "-autoexit", temp_path], 
                                      capture_output=True, timeout=60)
                if result.returncode == 0:
                    return
            except (FileNotFoundError, subprocess.TimeoutExpired):
                pass
            
            # Try opening with default application (usually QuickTime or browser)
            try:
                subprocess.run(["open", temp_path], check=True)
                print("Opening with default application...")
                return
            except subprocess.CalledProcessError:
                pass
            
            # If nothing worked, suggest alternatives
            print(f"Could not play automatically.")
            print(f"File saved to: {temp_path}")
            print("\nTo play the audio, try one of these:")
            print(f"  1. Install ffmpeg: brew install ffmpeg")
            print(f"  2. Open in browser: open {temp_path}")
            print(f"  3. Open with VLC: open -a VLC {temp_path}")
        elif system == "Linux":
            # Try different players in order of preference
            players = ["ffplay", "mpv", "vlc", "paplay", "aplay"]
            for player in players:
                try:
                    if player == "ffplay":
                        subprocess.run([player, "-nodisp", "-autoexit", temp_path], check=True, timeout=60)
                    else:
                        subprocess.run([player, temp_path], check=True, timeout=60)
                    break
                except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
                    continue
            else:
                print(f"No audio player found. File saved to: {temp_path}")
                print("Install ffmpeg: sudo apt-get install ffmpeg")
                print("Or install mpv: sudo apt-get install mpv")
        elif system == "Windows":
            subprocess.run(["start", temp_path], shell=True)
        else:
            print(f"Unsupported platform. File saved to: {temp_path}")
        
    except Exception as e:
        print(f"Error playing audio: {e}")
        if temp_path:
            print(f"File is available at: {temp_path}")
        print("You can play it manually with a media player that supports WebM format")

class QAConsole(cmd.Cmd):
    intro = 'Welcome to the Class Q&A Console. Type help or ? to list commands.\n'
    prompt = '(qa) '

    def do_list(self, arg):
        """List all questions"""
        list_questions()

    def do_classes(self, arg):
        """List all classes"""
        list_classes()

    def do_cquestions(self, arg):
        """List questions for a class. Usage: cquestions CLASS_ID"""
        if not arg:
            print("Please provide a class ID")
            return
        list_class_questions(arg.strip())

    def do_cstudents(self, arg):
        """List students for a class. Usage: cstudents CLASS_ID"""
        if not arg:
            print("Please provide a class ID")
            return
        list_class_students(arg.strip())

    def do_squestions(self, arg):
        """List student questions (questions FROM students TO teacher).
        Usage: squestions CLASS_ID
        Note: This is separate from teacher Q&A (questions FROM teacher TO students)"""
        if not arg:
            print("Please provide a class ID")
            return
        list_student_questions(arg.strip())

    def do_view(self, arg):
        """View a specific question and its answers.
        Usage: view QUESTION_ID"""
        if not arg:
            print("Please provide a question ID")
            return
        view_question(arg)

    def do_search(self, arg):
        """Search answers with various filters.
        Usage: search QUESTION_ID [student NAME] [after TIME] [before TIME]
        Example: search abc123 student John after "2025-11-09 10:00:00"
        """
        args = arg.split()
        if not args:
            print("Please provide a question ID")
            return

        q_id = args[0]
        student_name = None
        min_time = None
        max_time = None

        i = 1
        while i < len(args):
            if args[i] == "student" and i + 1 < len(args):
                student_name = args[i + 1]
                i += 2
            elif args[i] == "after" and i + 1 < len(args):
                try:
                    min_time = datetime.strptime(args[i + 1], "%Y-%m-%d %H:%M:%S").timestamp()
                    i += 2
                except ValueError:
                    print("Invalid time format. Use YYYY-MM-DD HH:MM:SS")
                    return
            elif args[i] == "before" and i + 1 < len(args):
                try:
                    max_time = datetime.strptime(args[i + 1], "%Y-%m-%d %H:%M:%S").timestamp()
                    i += 2
                except ValueError:
                    print("Invalid time format. Use YYYY-MM-DD HH:MM:SS")
                    return
            else:
                i += 1

        search_answers(q_id, student_name, min_time, max_time)

    def do_play(self, arg):
        """Play an audio recording.
        Usage: play FILENAME
        Example: play question_abc123_1699747200.webm
        
        You can get the filename from the 'view' or 'squestions' commands.
        """
        if not arg:
            print("Please provide an audio filename")
            print("Usage: play FILENAME")
            print("Example: play question_abc123_1699747200.webm")
            return
        
        play_audio(arg.strip())

    def do_quit(self, arg):
        """Exit the console"""
        print("\nGoodbye!")
        return True

    def do_exit(self, arg):
        """Exit the console"""
        return self.do_quit(arg)

    def emptyline(self):
        """Do nothing on empty line (return False to avoid repeating last command)"""
        return False

    def default(self, line):
        """Handle unknown commands"""
        print(f"Unknown command: {line}")
        print("Type 'help' or '?' to see available commands")

if __name__ == "__main__":
    try:
        QAConsole().cmdloop()
    except KeyboardInterrupt:
        print("\nGoodbye!")
        sys.exit(0)