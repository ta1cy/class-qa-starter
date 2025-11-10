#!/usr/bin/env python3
import requests
import sys
import time

BASE_URL = "http://127.0.0.1:8000"

def wait_for_server(timeout=10):
    start = time.time()
    while time.time() - start < timeout:
        try:
            r = requests.get(f"{BASE_URL}/v1/questions", timeout=1)
            if r.status_code == 200:
                return True
        except Exception:
            time.sleep(0.3)
    return False

def main():
    if not wait_for_server():
        print("Server is not reachable at http://127.0.0.1:8000", file=sys.stderr)
        sys.exit(1)

    # 1) Create class + teacher
    res = requests.post(f"{BASE_URL}/v1/classes", json={"name":"Demo Class","teacher_name":"Dr. Lee"}).json()
    class_id = res["class_id"]; teacher_id = res["teacher_id"]

    # 2) Create question (short answer)
    q = requests.post(
        f"{BASE_URL}/v1/classes/{class_id}/questions",
        headers={"X-User-Id": teacher_id},
        json={"type":"short","text":"What is 2 + 2?","choices":[]}
    ).json()
    q_id = q["id"]

    # 3) Enroll two students
    s1 = requests.post(f"{BASE_URL}/v1/classes/{class_id}/join", json={"name":"Alice","student_id":"A1"}).json()
    s2 = requests.post(f"{BASE_URL}/v1/classes/{class_id}/join", json={"name":"Bob","student_id":"B2"}).json()

    # 4) Submit answers
    requests.post(f"{BASE_URL}/v1/questions/{q_id}/answers", json={"user_id": s1["user_id"], "payload": "4"})
    time.sleep(0.5)
    requests.post(f"{BASE_URL}/v1/questions/{q_id}/answers", json={"user_id": s2["user_id"], "payload": "four"})

    print("Seed complete.")
    print(f"CLASS_ID={class_id}")
    print(f"TEACHER_ID={teacher_id}")
    print(f"QUESTION_ID={q_id}")

if __name__ == "__main__":
    main()
