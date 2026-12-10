"""Entry point for the packaged one-file app (PyInstaller).

Seeds data/questions.json next to the executable on first run, opens the
browser, then serves the game - same server run.py starts.
"""
import shutil
import sys
import threading
import webbrowser
from pathlib import Path

if getattr(sys, "frozen", False):
    bundled = Path(getattr(sys, "_MEIPASS", ".")) / "data" / "questions.json"
    dest = Path(sys.executable).resolve().parent / "data" / "questions.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists() and bundled.exists():
        shutil.copyfile(bundled, dest)

from wapa import create_app
from wapa.config import HOST, PORT

app = create_app()

if __name__ == "__main__":
    print("Quizy is starting - your browser will open in a moment.")
    print(f"Players join at http://<this computer's address>:{PORT}/play")
    print("Close this window to stop the game.")
    threading.Timer(2.5, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()
    app.run(host=HOST, port=PORT, threaded=True)
