"""HTML rendering helpers for the QMS web UI (stdlib only, auto-escaped)."""

from __future__ import annotations

from html import escape
from typing import Optional
from urllib.parse import urlencode

from qms.meta import Entity, Field
from qms.registry import ENTITIES, GROUPS

CSS = """
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,Segoe UI,Arial,sans-serif;color:#1d2733;background:#f3f5f8}
a{color:#0b5cad;text-decoration:none}a:hover{text-decoration:underline}
.top{background:#13283f;color:#fff;padding:10px 18px;display:flex;justify-content:space-between;align-items:center}
.top a{color:#cfe3ff}.wrap{display:flex;min-height:calc(100vh - 44px)}
nav{width:235px;background:#fff;border-right:1px solid #dde3ea;padding:10px 0;flex-shrink:0}
nav h4{margin:12px 16px 4px;font-size:11px;text-transform:uppercase;color:#6b7a8a;letter-spacing:.05em}
nav a{display:block;padding:4px 16px;color:#1d2733}nav a:hover{background:#eef4fb;text-decoration:none}
main{flex:1;padding:18px 24px;min-width:0}h1{font-size:21px;margin:0 0 12px}h2{font-size:16px;margin:20px 0 8px}
table{border-collapse:collapse;width:100%;background:#fff;border:1px solid #dde3ea}
th,td{padding:6px 8px;border-bottom:1px solid #e8edf2;text-align:left;vertical-align:top}
th{background:#f7f9fb;font-weight:600;font-size:12px;color:#44515f}
.kv th{width:240px}.btn,button{display:inline-block;background:#0b5cad;color:#fff;border:0;border-radius:4px;padding:6px 12px;cursor:pointer;font-size:13px}
.btn.sec{background:#5b6b7b}.btn.warn{background:#b4461a}
input,select,textarea{width:100%;padding:6px;border:1px solid #c5ced8;border-radius:4px;font:inherit}
textarea{min-height:70px}form.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px 18px;background:#fff;padding:14px;border:1px solid #dde3ea}
form.grid .full{grid-column:1/-1}label{font-weight:600;font-size:12px;display:block;margin-bottom:3px}
.help{color:#6b7a8a;font-size:11px}.badge{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;background:#e3e9f0}
.s-closed,.s-approved,.s-released,.s-active,.s-completed,.s-verified,.s-done,.s-issued{background:#d7f0dc;color:#17602a}
.s-on_hold,.s-quality_hold,.s-escalated,.s-rejected,.s-disqualified,.s-out_of_calibration,.s-quarantined{background:#fbd9d3;color:#8a2412}
.s-conditional,.s-interim_approval,.s-investigation,.s-in_review,.s-submitted{background:#fdf0c9;color:#7a5800}
.flash{padding:9px 12px;border-radius:4px;margin-bottom:12px}.err{background:#fbd9d3;color:#7a1d0d}.ok{background:#d7f0dc;color:#17602a}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:10px}
.card{background:#fff;border:1px solid #dde3ea;border-radius:6px;padding:10px 12px}.card b{font-size:22px;display:block}
.card.bad b{color:#b4461a}.toolbar{display:flex;gap:8px;align-items:center;margin-bottom:10px;flex-wrap:wrap}
.toolbar input,.toolbar select{width:auto}.actions form{display:inline-block;margin:0 6px 6px 0}
.overdue{color:#b4461a;font-weight:600}.muted{color:#6b7a8a}pre{white-space:pre-wrap;margin:0;font:inherit}
"""


def e(v) -> str:
    return escape("" if v is None else str(v))


def human(v: Optional[str]) -> str:
    return e(str(v).replace("_", " ")) if v not in (None, "") else ""


def badge(status: Optional[str]) -> str:
    return f'<span class="badge s-{e(status)}">{human(status)}</span>' if status else ""


def url(path: str, **params) -> str:
    params = {k: v for k, v in params.items() if v not in (None, "")}
    return path + ("?" + urlencode(params) if params else "")


def page(title: str, body: str, user=None, flash: Optional[tuple] = None) -> str:
    nav = ""
    if user:
        nav = '<nav><a href="/"><b>Dashboard</b></a><a href="/due">Due &amp; overdue</a>'
        for g in GROUPS:
            nav += f"<h4>{e(g)}</h4>"
            for ent in ENTITIES:
                if ent.group == g and not ent.parent:
                    nav += f'<a href="/m/{ent.key}">{e(ent.label)}</a>'
        nav += '<h4>Administration</h4><a href="/audit-log">Audit trail</a><a href="/users">Users</a></nav>'
    fl = f'<div class="flash {e(flash[0])}">{e(flash[1])}</div>' if flash else ""
    who = (f'{e(user.username)} ({human(user.role)}) &middot; <a href="/logout">Log out</a>' if user else "")
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{e(title)} - QMS</title>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'><style>{CSS}</style></head><body>"
            f'<div class="top"><b>Aftermarket Parts QMS</b><span>{who}</span></div>'
            f'<div class="wrap">{nav}<main>{fl}<h1>{e(title)}</h1>{body}</main></div></body></html>')


def table(headers: list, rows: list) -> str:
    if not rows:
        return '<p class="muted">No records.</p>'
    h = "".join(f"<th>{e(x)}</th>" for x in headers)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><tr>{h}</tr>{b}</table>"


def field_input(f: Field, value, options: Optional[list] = None) -> str:
    """Render a form control; ``options`` holds (id, label) for fk selects."""
    name, req = e(f.name), (" required" if f.required else "")
    if f.kind == "longtext":
        ctl = f'<textarea name="{name}"{req}>{e(value)}</textarea>'
    elif f.kind == "bool":
        chk = " checked" if value in (1, True, "1", "on") else ""
        ctl = f'<input type="hidden" name="{name}" value="0"><input type="checkbox" style="width:auto" name="{name}" value="1"{chk}>'
    elif f.kind == "choice":
        opts = "" if f.required else '<option value=""></option>'
        opts += "".join(f'<option value="{e(c)}"{" selected" if str(value) == c else ""}>{human(c)}</option>'
                        for c in f.choices)
        ctl = f'<select name="{name}"{req}>{opts}</select>'
    elif f.kind == "multichoice":
        sel = set(str(value or "").split(","))
        ctl = "".join(f'<label style="font-weight:400"><input type="checkbox" style="width:auto" name="{name}" '
                      f'value="{e(c)}"{" checked" if c in sel else ""}> {human(c)}</label>' for c in f.choices)
    elif f.kind == "fk":
        opts = '<option value=""></option>' + "".join(
            f'<option value="{i}"{" selected" if str(value) == str(i) else ""}>{e(lbl)}</option>'
            for i, lbl in (options or []))
        ctl = f'<select name="{name}"{req}>{opts}</select>'
    else:
        typ = {"int": "number", "real": "number", "date": "date"}.get(f.kind, "text")
        step = ' step="any"' if f.kind == "real" else ""
        ctl = f'<input type="{typ}"{step} name="{name}" value="{e(value)}"{req}>'
    full = ' class="full"' if f.kind in ("longtext", "multichoice") else ""
    star = " *" if f.required else ""
    hlp = f'<div class="help">{e(f.help)}</div>' if f.help else ""
    return f"<div{full}><label>{e(f.title)}{star}</label>{ctl}{hlp}</div>"


def format_value(ent: Entity, f: Field, value, fk_label=None) -> str:
    if value in (None, ""):
        return ""
    if f.kind == "fk":
        return f'<a href="/m/{f.ref}/{int(value)}">{e(fk_label or "#" + str(value))}</a>'
    if f.kind == "bool":
        return "Yes" if value else "No"
    if f.kind == "choice":
        return human(value)
    if f.kind == "multichoice":
        return ", ".join(human(v) for v in str(value).split(",") if v)
    if f.kind == "longtext":
        return f"<pre>{e(value)}</pre>"
    return e(value)
