"""One job from evaluation/ask_gemma.json: a version of Dave, some chats, and what the real home model makes of them."""
import json
import os
import subprocess
import sys

job = json.loads(os.environ["JOB"])
subprocess.run(["git", "worktree", "add", "-q", "/tmp/version", job["ref"]], check=True)
done = subprocess.run([sys.executable, "evaluation/run.py", "--code", "/tmp/version", "--scenes", job["scenes"], "--only", job.get("only", ""), "--go", job.get("go", "1"),
                       "--meaning", "/tmp/meaning", "--ollama", "http://127.0.0.1:11434", "--answers", "/tmp/answers.json", "--ask", "/tmp/ask.json", "--out", "/tmp/out.json"])
if done.returncode:
    sys.exit(done.returncode)
for r in json.load(open("/tmp/out.json")):
    keep = {k: r.get(k) for k in ("id", "kind", "chat", "wants", "answer", "went", "calls", "retried", "auto")}
    print("RESULT " + json.dumps({"job": job["name"], **keep, "told": r.get("asked", "")[-900:]}, ensure_ascii=False))
