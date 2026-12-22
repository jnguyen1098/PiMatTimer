"""LAN exports for the timer. Run in the timer process so exit stops the server."""

from datetime import datetime
from io import BytesIO
from pathlib import Path
from subprocess import CalledProcessError, TimeoutExpired, check_output
from threading import Thread

from flask import Flask, abort, render_template, send_file
from werkzeug.serving import make_server

app = Flask(__name__, static_folder=None)
BASE = Path(__file__).resolve().parents[1]


@app.route("/")
def index():
    return render_template(
        "index.html", title="CubeTimer!", time=datetime.now().strftime("%Y-%m-%d %H:%M")
    )


@app.route("/solves<puzzle>.txt")
def download(puzzle):
    if puzzle not in {f"{n}x{n}x{n}" for n in range(2, 8)}:
        abort(404)
    try:
        folder = app.config.get("SOLVES", BASE / "solves")
        return send_file(folder / f"solves{puzzle}.txt", as_attachment=True)
    except FileNotFoundError:
        abort(404, "No solves yet for this puzzle.")


@app.route("/screenshot")
def screenshot():
    try:
        capture = app.config.get("CAPTURE_PNG")
        png = capture() if capture else check_output(["scrot", "-"], timeout=5)
    except (OSError, CalledProcessError, TimeoutExpired):
        abort(503, "Screen capture requires scrot and an X11 display.")
    return send_file(
        BytesIO(png), mimetype="image/png", download_name="screenschot.png", as_attachment=True
    )


@app.post("/shutdown")
def shutdown():
    app.config["SERVER"].shutdown()
    return "Shutting down..."


def start(address, solves=None):
    server = make_server(address, 8080, app, threaded=True)
    app.config["SOLVES"] = Path(solves) if solves is not None else BASE / "solves"
    app.config["SERVER"] = server
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    return worker


if __name__ == "__main__":
    start("0.0.0.0").join()
