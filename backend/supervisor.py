import signal
import subprocess
import sys
import time


def main():
    stopping = False

    def stop(_signal, _frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    processes = []
    try:
        processes.append(subprocess.Popen([sys.executable, "-m", "backend.worker"]))
        processes.append(subprocess.Popen([
            "gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4",
            "--timeout", "120", "backend.wsgi:app",
        ]))
        while not stopping:
            for process in processes:
                status = process.poll()
                if status is not None:
                    print(f"Service exited unexpectedly with status {status}.", file=sys.stderr)
                    return 1
            time.sleep(1)
        return 0
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    sys.exit(main())
