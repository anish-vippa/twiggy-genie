"""Run the local web application and the optional MCP companion."""
import argparse
import os
import socket
import subprocess
import sys
import time


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-mcp", action="store_true", help="Run the web UI without the MCP companion")
    args = parser.parse_args()
    child = None
    try:
        if not args.no_mcp:
            child = subprocess.Popen([sys.executable, "-m", "app.mcp_server"])
            for _ in range(100):
                if child.poll() is not None:
                    raise RuntimeError("MCP companion exited. Check its output or use --no-mcp.")
                try:
                    with socket.create_connection(("127.0.0.1", 8001), timeout=0.2):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("MCP companion did not start.")
            os.environ["TWIGGY_MCP_URL"] = "http://127.0.0.1:8001/mcp"
        import uvicorn
        uvicorn.run("app.main:app", host=os.getenv("TWIGGY_WEB_HOST", "127.0.0.1"), port=8000)
    finally:
        if child and child.poll() is None:
            child.terminate()
            child.wait(timeout=10)


if __name__ == "__main__":
    main()
