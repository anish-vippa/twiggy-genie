"""Start the local web application and MCP companion."""
import argparse
import importlib
import os
import socket
import subprocess
import sys
import time


def check_port(host, port, label):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
        except OSError as exc:
            raise RuntimeError(f"{label} port {port} is unavailable. Choose another port with the startup options.") from exc


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-mcp", action="store_true", help="Run browsing without the Genie companion")
    parser.add_argument("--web-port", type=int, default=8000)
    parser.add_argument("--mcp-port", type=int, default=int(os.getenv("TWIGGY_MCP_PORT", "8001")))
    args = parser.parse_args()
    if not (1 <= args.web_port <= 65535 and 1 <= args.mcp_port <= 65535):
        parser.error("Ports must be between 1 and 65535.")
    if not args.no_mcp and args.web_port == args.mcp_port:
        parser.error("Web and MCP ports must differ.")
    for module in ("fastapi", "uvicorn", "mcp", "google.genai"):
        try:
            importlib.import_module(module)
        except ImportError:
            parser.exit(2, f"Missing dependency {module}. Install requirements.txt in the active environment.\n")
    host = os.getenv("TWIGGY_WEB_HOST", "127.0.0.1")
    from .catalogue import DATA
    if any(not (DATA / name).exists() for name in ("restaurants.json", "dishes.json")):
        parser.exit(2, "Catalogue files are missing. Run python -m scripts.seed <original-zip-path> first.\n")
    child = None
    try:
        check_port(host, args.web_port, "Web")
        if not args.no_mcp:
            check_port("127.0.0.1", args.mcp_port, "MCP")
            from .retrieval import build_index
            print(build_index(), flush=True)
            env = {**os.environ, "TWIGGY_MCP_PORT": str(args.mcp_port)}
            child = subprocess.Popen([sys.executable, "-m", "app.mcp_server"], env=env)
            for _ in range(300):
                if child.poll() is not None:
                    raise RuntimeError("MCP companion exited. Check its startup output.")
                try:
                    with socket.create_connection(("127.0.0.1", args.mcp_port), timeout=0.2):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("MCP companion did not start within 30 seconds.")
            os.environ["TWIGGY_MCP_URL"] = f"http://127.0.0.1:{args.mcp_port}/mcp"
        else:
            os.environ.pop("TWIGGY_MCP_URL", None)
        if not os.getenv("GEMINI_API_KEY"):
            print("GEMINI_API_KEY is unset. Browsing works; Genie chat is unavailable.", file=sys.stderr)
        import uvicorn
        uvicorn.run("app.main:app", host=host, port=args.web_port)
    except RuntimeError as exc:
        parser.exit(2, f"Startup failed: {exc}\n")
    finally:
        if child and child.poll() is None:
            child.terminate()
            child.wait(timeout=10)


if __name__ == "__main__":
    main()
