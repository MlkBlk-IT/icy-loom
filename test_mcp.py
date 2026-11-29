
import subprocess
import json
import time
import os

ic_loom_path = "D:/Icy-Loom"
venv_python = os.path.join(ic_loom_path, ".venv", "Scripts", "python.exe")

proc = subprocess.Popen(
    [venv_python, "-m", "icyloom", "mcp", "--transport", "stdio"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    cwd=ic_loom_path,
    env={**os.environ, "PYTHONPATH": os.path.join(ic_loom_path, "src")},
    text=True,
    bufsize=1
)

time.sleep(2)

initialize_request = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1.0"}
    }
}

proc.stdin.write(json.dumps(initialize_request) + "\n")
proc.stdin.flush()

for i in range(10):
    line = proc.stdout.readline()
    if line:
        print(f"Line {i}: {line.strip()}")
        try:
            response = json.loads(line)
            if "result" in response and "tools" in response["result"]:
                tools = response["result"]["tools"]
                print(f"SUCCESS: {len(tools)} tools")
                print(f"Tools: {[t.get("name") for t in tools]}")
                break
        except:
            pass

proc.terminate()
