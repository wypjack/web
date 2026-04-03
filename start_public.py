import re
import signal
import subprocess
import sys
import time
from urllib.request import urlopen


def wait_local_server(url: str, timeout_sec: int = 20) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def main() -> int:
    print("启动后端服务: uvicorn app:app --host 127.0.0.1 --port 8000")
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", "8000"]
    )

    if not wait_local_server("http://127.0.0.1:8000/api/feed"):
        print("本地服务启动失败，请先执行: pip install -r requirements.txt")
        server.terminate()
        return 1

    print("本地服务已启动，正在创建公网隧道...")
    print("请保持这个窗口打开；关闭后外网链接会失效。\n")

    ssh_cmd = [
        "ssh",
        "-o",
        "StrictHostKeyChecking=no",
        "-o",
        "ServerAliveInterval=60",
        "-R",
        "80:localhost:8000",
        "nokey@localhost.run",
    ]
    tunnel = subprocess.Popen(
        ssh_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="ignore",
        bufsize=1,
    )

    public_url_found = False
    try:
        for line in tunnel.stdout:
            text = line.rstrip("\n")
            if text:
                print(text)
            if not public_url_found:
                m = re.search(r"https://[a-zA-Z0-9.-]+", text)
                if m:
                    public_url_found = True
                    print("\n你的外网链接：", m.group(0))
                    print("把这个链接发给别人即可访问。\n")
    except KeyboardInterrupt:
        pass
    finally:
        if tunnel.poll() is None:
            tunnel.terminate()
        if server.poll() is None:
            server.send_signal(signal.SIGTERM)
            time.sleep(1)
            if server.poll() is None:
                server.terminate()
        print("已停止服务。")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
