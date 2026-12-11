"""Stdlib web application for the QMS (no third-party dependencies).

Run with ``python -m qms --db-path qms.db serve --port 8000``.
Security: PBKDF2 login, HttpOnly SameSite session cookies, CSRF tokens on
every POST, role-based permission checks in the service layer, HTML escaping.
"""

from __future__ import annotations

import secrets
import threading
import time
from http import cookies
from typing import Optional
from urllib.parse import parse_qs
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from qms.core import QMSCore
from qms.database import QMSDatabase
from qms.records import RecordService, ValidationError, WorkflowError
from qms.web_html import e, page
from qms import web_views as views

SESSION_TTL = 8 * 3600


class Request:
    def __init__(self, environ: dict):
        self.method = environ["REQUEST_METHOD"]
        self.path = environ.get("PATH_INFO", "/") or "/"
        self.query = {k: v[-1] for k, v in parse_qs(environ.get("QUERY_STRING", "")).items()}
        self.form: dict = {}
        self.form_multi: dict = {}
        if self.method == "POST":
            size = int(environ.get("CONTENT_LENGTH") or 0)
            raw = environ["wsgi.input"].read(min(size, 2_000_000)).decode("utf-8", "replace")
            self.form_multi = parse_qs(raw, keep_blank_values=True)
            self.form = {k: v[-1] for k, v in self.form_multi.items()}
        c = cookies.SimpleCookie(environ.get("HTTP_COOKIE", ""))
        self.sid = c["qms_session"].value if "qms_session" in c else None


class Response:
    def __init__(self, body: str = "", status: str = "200 OK", headers: Optional[list] = None):
        self.body, self.status, self.headers = body, status, headers or []


def redirect(location: str, flash: Optional[tuple] = None, session: Optional[dict] = None) -> Response:
    if flash and session is not None:
        session["flash"] = flash
    return Response("", "303 See Other", [("Location", location)])


class QMSWebApp:
    """WSGI application."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.sessions: dict = {}
        self.lock = threading.Lock()
        db = QMSDatabase(db_path)
        db.init_schema()
        db.close()

    # ---- WSGI ------------------------------------------------------------

    def __call__(self, environ, start_response):
        req = Request(environ)
        with self.lock:  # SQLite + single connection: serialise requests
            db = QMSDatabase(self.db_path)
            try:
                resp = self.dispatch(req, db)
            except Exception as exc:  # pragma: no cover - last-resort guard
                resp = Response(page("Error", f"<p>{e(type(exc).__name__)}: {e(exc)}</p>"), "500 Internal Server Error")
            finally:
                db.close()
        headers = [("Content-Type", "text/html; charset=utf-8"), ("X-Frame-Options", "DENY"),
                   ("X-Content-Type-Options", "nosniff"), ("Cache-Control", "no-store")] + resp.headers
        start_response(resp.status, _dedupe(headers))
        return [resp.body.encode("utf-8")]

    # ---- sessions --------------------------------------------------------

    def session(self, req: Request) -> Optional[dict]:
        s = self.sessions.get(req.sid or "")
        if s and s["expires"] > time.time():
            s["expires"] = time.time() + SESSION_TTL
            return s
        return None

    def dispatch(self, req: Request, db: QMSDatabase) -> Response:
        core = QMSCore(db)
        svc = RecordService(core)
        sess = self.session(req)
        if req.path == "/login":
            return self.login(req, core)
        if sess is None:
            return redirect("/login")
        user = core.get_user(sess["user_id"])
        if user is None or not user.is_active:
            self.sessions.pop(req.sid, None)
            return redirect("/login")
        if req.method == "POST" and not secrets.compare_digest(req.form.get("csrf", ""), sess["csrf"]):
            return Response(page("Forbidden", "<p>Invalid or missing CSRF token.</p>", user), "403 Forbidden")
        if req.path == "/logout":
            self.sessions.pop(req.sid, None)
            return Response("", "303 See Other", [("Location", "/login"),
                                                  ("Set-Cookie", "qms_session=; Max-Age=0; Path=/")])
        ctx = views.Ctx(req=req, svc=svc, core=core, user=user, session=sess)
        try:
            resp = views.route(ctx)
        except PermissionError as exc:
            resp = self._back(req, sess, ("err", f"Permission denied: {exc}"))
        except (ValidationError, WorkflowError, LookupError, ValueError) as exc:
            if req.method == "POST":
                resp = self._back(req, sess, ("err", str(exc).strip("'\"")))
            else:
                resp = Response(page("Not found", f"<p>{e(exc)}</p>", user), "404 Not Found")
        if resp is None:
            resp = Response(page("Not found", "<p>Page not found.</p>", user), "404 Not Found")
        return resp

    def _back(self, req: Request, sess: dict, flash: tuple) -> Response:
        sess["flash"] = flash
        sess["form_retry"] = {k: v for k, v in req.form_multi.items() if k != "csrf"}
        back = req.path[: -len("/transition")] if req.path.endswith("/transition") else req.path
        if back == "/users" or not back.startswith("/"):
            back = "/users"
        query = "" if req.path.endswith("/transition") else ("?" + "&".join(f"{k}={v}" for k, v in req.query.items()) if req.query else "")
        return redirect(back + query)

    def login(self, req: Request, core: QMSCore) -> Response:
        msg = None
        if req.method == "POST":
            u = core.authenticate(req.form.get("username", ""), req.form.get("password", ""))
            if u:
                sid = secrets.token_urlsafe(32)
                self.sessions[sid] = {"user_id": u.id, "csrf": secrets.token_urlsafe(24),
                                      "expires": time.time() + SESSION_TTL}
                return Response("", "303 See Other", [
                    ("Location", "/"),
                    ("Set-Cookie", f"qms_session={sid}; HttpOnly; SameSite=Strict; Path=/")])
            msg = ("err", "Invalid username or password.")
        body = ('<form method="post" class="grid" style="max-width:360px;grid-template-columns:1fr">'
                '<div><label>Username</label><input name="username" autofocus required></div>'
                '<div><label>Password</label><input type="password" name="password" required></div>'
                '<div><button>Sign in</button></div></form>')
        if not core.list_users():
            body += '<p class="muted">No users yet. Create one: <code>python -m qms add-user --username admin --email a@x.com --role admin</code> or run <code>python -m qms seed-demo</code>.</p>'
        return Response(page("Sign in", body, None, msg))


def _dedupe(headers: list) -> list:
    seen, out = set(), []
    for k, v in reversed(headers):
        if k.lower() == "set-cookie" or k.lower() not in seen:
            out.append((k, v))
            seen.add(k.lower())
    return list(reversed(out))


class _ThreadingWSGIServer(ThreadingMixIn, WSGIServer):
    """Serve each connection in its own thread.

    Browsers (notably Chrome) open speculative connections that never send a
    request; a single-threaded server blocks on them and the page hangs.
    """

    daemon_threads = True
    allow_reuse_address = True


class _QuietHandler(WSGIRequestHandler):
    timeout = 30  # drop idle / stalled connections

    def log_message(self, fmt, *args):  # keep console readable
        pass


def serve(db_path: str, host: str = "127.0.0.1", port: int = 8000) -> None:
    app = QMSWebApp(db_path)
    httpd = make_server(host, port, app, server_class=_ThreadingWSGIServer, handler_class=_QuietHandler)
    print(f"QMS web UI running at http://{host}:{port}  (Ctrl+C to stop)", flush=True)
    # Run the server in a background thread so Ctrl+C is always delivered to
    # the main thread (on Windows a blocking socket call can swallow it).
    worker = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True)
    worker.start()
    try:
        while worker.is_alive():
            worker.join(0.5)
    except KeyboardInterrupt:
        print("Stopping QMS web UI...", flush=True)
    finally:
        httpd.shutdown()
        httpd.server_close()

