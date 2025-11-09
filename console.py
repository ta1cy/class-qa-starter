#!/usr/bin/env python3
import requests
import json
from datetime import datetime
import argparse
import sys
import textwrap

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
        if question["type"] == "mcq":
            print("\nResults:")
            for choice, count in results["counts"].items():
                pct = round(100 * count / results["total"]) if results["total"] else 0
                print(f"{choice}: {count} ({pct}%)")
        else:
            print("\nAnswers:")
            print("-" * 80)
            for answer in results["samples"]:
                # Get student name
                user = requests.get(f"{BASE_URL}/v1/users/{answer['user_id']}").json()
                name = user.get("name", "Anonymous")
                duration = format_duration(answer["answered_at"] - question["created_at"])
                
                print(f"Student: {name}")
                print(f"Response time: {duration}")
                # Wrap long answers for better readability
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
                user = requests.get(f"{BASE_URL}/v1/users/{answer['user_id']}").json()
                name = user.get("name", "Anonymous")
                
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

def main():
    parser = argparse.ArgumentParser(description="Class Q&A Server Console")
    subparsers = parser.add_subparsers(dest="command", help="Command to execute")
    
    # List questions command
    subparsers.add_parser("list", help="List all questions")
    
    # View question command
    view_parser = subparsers.add_parser("view", help="View a specific question and its answers")
    view_parser.add_argument("question_id", help="ID of the question to view")
    
    # Search answers command
    search_parser = subparsers.add_parser("search", help="Search answers with filters")
    search_parser.add_argument("--question", "-q", help="Question ID to search within")
    search_parser.add_argument("--student", "-s", help="Filter by student name (case-insensitive)")
    search_parser.add_argument("--after", "-a", help="Show answers after timestamp (YYYY-MM-DD HH:MM:SS)")
    search_parser.add_argument("--before", "-b", help="Show answers before timestamp (YYYY-MM-DD HH:MM:SS)")
    
    args = parser.parse_args()
    
    if args.command == "list":
        list_questions()
    elif args.command == "view":
        view_question(args.question_id)
    elif args.command == "search":
        # Convert timestamp strings to unix timestamps
        min_time = None
        max_time = None
        if args.after:
            min_time = datetime.strptime(args.after, "%Y-%m-%d %H:%M:%S").timestamp()
        if args.before:
            max_time = datetime.strptime(args.before, "%Y-%m-%d %H:%M:%S").timestamp()
            
        search_answers(args.question, args.student, min_time, max_time)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()