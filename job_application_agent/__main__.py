import argparse
import sys

def main():
    parser = argparse.ArgumentParser(description="Job Application Agent Service")
    parser.add_argument("--server", action="store_true", help="Run FastAPI / MCP HTTP server on port 8001")
    parser.add_argument("--port", type=int, default=9222, help="Chrome CDP port for worker (default: 9222)")
    parser.add_argument("--poll-interval", type=int, default=5, help="Worker queue polling interval in seconds")
    parser.add_argument("--cooldown", type=int, default=5, help="Cooldown delay between tasks")
    args, unknown = parser.parse_known_args()

    if args.server:
        import uvicorn
        from .server import app
        uvicorn.run(app, host="127.0.0.1", port=8001)
    else:
        from .src.worker import CapacityAwareWorker
        worker = CapacityAwareWorker(
            port=args.port,
            poll_interval_seconds=args.poll_interval,
            cooldown_seconds=args.cooldown
        )
        worker.run()

if __name__ == "__main__":
    main()
