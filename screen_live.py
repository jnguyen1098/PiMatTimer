"""Interactive, loopback-only window onto a disposable Xvfb timer."""

import os
import re
import secrets
import sys
from concurrent.futures import Future
from contextlib import ExitStack
from queue import Empty, Queue
from threading import Event, Thread

from flask import Flask, Response, abort, jsonify, render_template, request
from werkzeug.serving import WSGIRequestHandler, make_server

from lab import Recorder
from miniscreen import HEIGHT, WIDTH, virtual_mat

PORT = 18766


def valid_input(data):
    if not isinstance(data, dict):
        return False
    kind = data.get("action")
    if kind == "pad":
        return type(data.get("pad")) is int and data["pad"] in (0, 1) and type(data.get("down")) is bool
    if kind == "tap":
        return (
            type(data.get("x")) is int
            and 0 <= data["x"] < WIDTH
            and type(data.get("y")) is int
            and 0 <= data["y"] < HEIGHT
        )
    return kind in ("reset", "release", "end")


def create_app(submit, version):
    app = Flask(
        __name__,
        template_folder="webserver/templates",
        static_folder="webserver/static",
        static_url_path="/static",
    )
    app.config.update(TOKEN=secrets.token_hex(32), MAX_CONTENT_LENGTH=1024)

    @app.before_request
    def private():
        if not re.fullmatch(r"(127\.0\.0\.1|localhost)(:\d+)?", request.host):
            abort(403)
        if request.path in ("/input", "/frame.png", "/trace.json"):
            token = request.headers.get("X-Screen-Token", "")
            if (
                not token.isascii()
                or not secrets.compare_digest(token, app.config["TOKEN"])
                or request.headers.get("Sec-Fetch-Site") == "cross-site"
                or (request.origin and request.origin != request.host_url.rstrip("/"))
            ):
                abort(403)

    @app.after_request
    def headers(r):
        r.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; "
                "object-src 'none'; base-uri 'none'; media-src 'self' blob:",
            }
        )
        return r

    @app.get("/")
    def index():
        return render_template("screen.html", token=app.config["TOKEN"], version=version)

    @app.get("/health")
    def health():
        return jsonify(app="PiMatTimer preview", version=version, width=WIDTH, height=HEIGHT)

    @app.get("/frame.png")
    def frame():
        png, state = submit(dict(action="frame"))
        return Response(png, mimetype="image/png", headers={"X-Screen-State": state})

    @app.get("/trace.json")
    def trace():
        return jsonify(submit({"action": "trace"}))

    @app.post("/input")
    def input_event():
        data = request.get_json(silent=True)
        if not valid_input(data):
            abort(400)
        return jsonify(submit(data))

    return app


class Quiet(WSGIRequestHandler):
    def log_request(self, code="-", size=None):
        if isinstance(code, int) and code >= 400:
            super().log_request(code, size)


def fresh(stack, write=None, read=None):
    mat = stack.enter_context(virtual_mat())
    recorder = Recorder()
    recorder.attach(mat.app.session)
    worker = None
    if write is not None:
        from framebuffer import Renderer, mirror_app

        worker = stack.enter_context(mirror_app(mat.app, Renderer(write, read=read)))
    return mat, recorder, worker


def serve(version, *, panel=False):
    """Serialize all reads, GPIO edges and screen taps on Tk's owning thread."""
    pending: Queue = Queue(maxsize=24)
    done = Event()

    def submit(data):
        result: Future = Future()
        pending.put((data, result), timeout=2)
        return result.result(timeout=5)

    def disconnected():
        try:
            while os.read(sys.stdin.fileno(), 1):
                pass
        finally:
            done.set()

    with ExitStack() as devices, ExitStack() as stack:
        write = read = None
        if panel:
            if os.getenv("PIMAT_TEST_DISPLAY") != "1":
                raise RuntimeError("Use the disposable panel preview")
            from framebuffer import panel_buffer

            write, read = devices.enter_context(panel_buffer())
        mat, recorder, worker = fresh(stack, write, read)
        app = create_app(submit, version)
        with make_server("127.0.0.1", PORT, app, threaded=True, request_handler=Quiet) as server:
            Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
            Thread(target=disconnected, daemon=True).start()
            print(f"Live mini screen at http://127.0.0.1:{PORT}/", flush=True)
            try:
                while not done.is_set():
                    mat.pump(0)
                    if worker is not None:
                        worker.check()
                    try:
                        event, reply = pending.get(timeout=0.005)
                    except Empty:
                        continue
                    try:
                        action = event["action"]
                        if action == "frame":
                            _, png = mat.capture()
                            reply.set_result((png, mat.state))
                            continue
                        if action == "trace":
                            reply.set_result({**recorder.data(), "version": version})
                            continue
                        if action in ("pad", "release", "tap"):
                            recorder.capture(event)
                        if action == "pad":
                            mat.pad(event["pad"], event["down"])
                        elif action == "release":
                            mat.pad(0, False)
                            mat.pad(1, False)
                        elif action == "tap":
                            mat.tap(event["x"], event["y"])
                            if mat.closed:
                                done.set()
                        elif action == "reset":
                            stack.close()
                            mat, recorder, worker = fresh(stack, write, read)
                        elif action == "end":
                            done.set()
                        reply.set_result({"ended": done.is_set()})
                    except Exception as exc:
                        reply.set_exception(exc)
                        raise
            finally:
                server.shutdown()


if __name__ == "__main__":
    serve(sys.argv[1], panel=sys.argv[2:] == ["panel"])
