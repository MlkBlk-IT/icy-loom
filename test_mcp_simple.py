import subprocess, json, time, os
ic = "D:/Icy-Loom"
vp = os.path.join(ic, ".venv", "Scripts", "python.exe")
p = subprocess.Popen([vp, "-m", "icyloom", "mcp", "--transport", "stdio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ic, env={**os.environ, "PYTHONPATH": os.path.join(ic, "src")}, text=True)
time.sleep(2)
init = {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"test","version":"1.0"}}}
p.stdin.write(json.dumps(init)+"\n")
p.stdin.flush()
for i in range(10):
    line = p.stdout.readline()
    if line:
        try:
            r = json.loads(line)
            if "result" in r and "tools" in r["result"]:
                t = r["result"]["tools"]
                print(f"SUCCESS: {len(t)} tools: {[x["name"] for x in t]}")
                break
        except: pass
p.terminate()
