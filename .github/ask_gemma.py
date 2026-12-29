"""One job from evaluation/ask_gemma.json: a version of Dave, some chats, and what the real home model makes of them."""
import json
import os
import subprocess
import sys

job = json.loads(os.environ["JOB"])
if job.get("fetch"):                      # whether a public page can be reached, and what comes back
    import urllib.request
    import time
    for url in job["fetch"]:
        time.sleep(1)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "CaptainDiscordBot/dev (private flight simulation group)"}), timeout=20) as page:
                print("RESULT " + json.dumps({"job": job["name"], "url": url, "status": page.status, "text": page.read(job.get("most", 6000)).decode("utf-8", "replace")}))
        except Exception as error:
            print("RESULT " + json.dumps({"job": job["name"], "url": url, "status": str(error)}))
    sys.exit()
subprocess.run(["git", "worktree", "add", "-q", "/tmp/version", job["ref"]], check=True)
for model in {job.get("model"), job.get("online")} - {None, "", "none"}:
    subprocess.run(["docker", "exec", "ollama", "ollama", "pull", model], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
shared = ["--code", "/tmp/version", "--scenes", job["scenes"], "--only", job.get("only", ""), "--go", job.get("go", "1"), "--meaning", "/tmp/meaning", "--ollama", "http://127.0.0.1:11434", "--out", "/tmp/out.json"]
if job.get("how"):
    command = [sys.executable, f"evaluation/{job.get('with', 'converse')}.py", *shared, "--as", job["how"], "--model", job.get("model", "gemma4:e2b-it-qat"), "--online", job.get("online", "")]
else:
    command = [sys.executable, "evaluation/run.py", *shared, "--answers", "/tmp/answers.json", "--ask", "/tmp/ask.json"]
done = subprocess.run(command)
if done.returncode:
    sys.exit(done.returncode)
for r in json.load(open("/tmp/out.json")):
    if job.get("how"):
        print("RESULT " + json.dumps({"job": job["name"], **r}, ensure_ascii=False))
        continue
    keep = {k: r.get(k) for k in ("id", "kind", "chat", "wants", "answer", "went", "calls", "retried", "auto")}
    print("RESULT " + json.dumps({"job": job["name"], **keep, "told": r.get("asked", "")[-900:]}, ensure_ascii=False))
sys.stdout.flush()
subprocess.run("docker exec ollama ollama ps; free -m", shell=True)
