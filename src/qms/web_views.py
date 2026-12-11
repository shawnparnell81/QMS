"""Page handlers for the QMS web UI."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Optional

from qms.meta import Entity
from qms.models import VALID_ROLES
from qms.records import RecordService
from qms.registry import ENTITIES, ENTITY_MAP, GROUPS, children_of, get_entity
from qms.reports import due_items, kpis, lot_trace, spc_analysis
from qms.web_html import badge, e, field_input, format_value, human, page, table, url


@dataclass
class Ctx:
    req: object
    svc: RecordService
    core: object
    user: object
    session: dict

    def render(self, title: str, body: str):
        from qms.web import Response
        return Response(page(title, body, self.user, self.session.pop("flash", None)))

    def redirect(self, location: str, flash: Optional[tuple] = None):
        from qms.web import redirect
        return redirect(location, flash, self.session)

    @property
    def csrf(self) -> str:
        return f'<input type="hidden" name="csrf" value="{e(self.session["csrf"])}">'

    def can(self, perm: str) -> bool:
        return self.core.has_permission(self.user.id, perm)


ROUTES = [
    (r"/", "dashboard"), (r"/due", "due"), (r"/audit-log", "audit_log"), (r"/users", "users"),
    (r"/m/(\w+)", "module_list"), (r"/m/(\w+)/new", "module_new"), (r"/m/(\w+)/(\d+)", "detail"),
    (r"/m/(\w+)/(\d+)/edit", "edit"), (r"/m/(\w+)/(\d+)/transition", "transition"),
    (r"/m/spc_characteristics/(\d+)/chart", "spc_chart"), (r"/m/production_lots/(\d+)/trace", "trace"),
]


def route(ctx: Ctx):
    for pattern, name in sorted(ROUTES, key=lambda r: -len(r[0])):
        m = re.fullmatch(pattern, ctx.req.path)
        if m:
            return globals()["v_" + name](ctx, *m.groups())
    return None


def _entity(key: str) -> Entity:
    if key not in ENTITY_MAP:
        raise LookupError(f"Unknown module {key}")
    return ENTITY_MAP[key]


def _fk_options(ctx: Ctx, ref: str) -> list:
    return [(r["id"], ctx.svc.display(ref, r)) for r in ctx.svc.list(ref, limit=1000)]


def _cell(ctx: Ctx, ent: Entity, f, rec: dict) -> str:
    v = rec.get(f.name)
    lbl = ctx.svc.label_for(f.ref, v) if f.kind == "fk" and v else None
    if f.kind == "date" and v and f.name in ("due_date", "response_due", "next_due_date", "expiry_date") \
            and v < _today() and rec.get("status") not in ("closed", "done", "verified", "retired"):
        return f'<span class="overdue">{e(v)}</span>'
    if f.kind == "longtext" and v:
        return e(v if len(v) < 80 else v[:77] + "...")
    return format_value(ent, f, v, lbl)


def _today() -> str:
    from qms.core import _today as t
    return t()


def _record_table(ctx: Ctx, ent: Entity, rows: list, hide: Optional[str] = None) -> str:
    cols = [f for f in ent.fields if f.list and f.name != hide]
    headers = ["#"] + [f.title for f in cols] + (["Status"] if ent.has_status else [])
    body = []
    for r in rows:
        cells = [f'<a href="/m/{ent.key}/{r["id"]}">{r["id"]}</a>'] + [_cell(ctx, ent, f, r) for f in cols]
        if ent.number_field and cols and cols[0].name == ent.number_field:
            cells[1] = f'<a href="/m/{ent.key}/{r["id"]}">{cells[1]}</a>'
        if ent.has_status:
            cells.append(badge(r["status"]))
        body.append(cells)
    return table(headers, body)


# ---------------------------------------------------------------------------

def v_dashboard(ctx: Ctx):
    k = kpis(ctx.svc)
    bad_if_positive = {"open_critical_ncrs", "overdue_capas", "safety_complaints_open", "gauges_overdue",
                       "gauges_out_of_service", "training_expired", "lots_on_hold", "documents_review_due"}
    cards = "".join(
        f'<div class="card{" bad" if n in bad_if_positive and v else ""}"><b>{e("-" if v is None else v)}</b>{human(n)}</div>'
        for n, v in k.items() if n != "as_of")
    due = due_items(ctx.svc, 14)[:15]
    due_rows = [[f'<a href="/m/{d["module"]}/{d["id"]}">{e(d["record"])}</a>', e(d["label"]), human(d["field"]),
                 f'<span class="{"overdue" if d["overdue"] else ""}">{e(d["due"])}</span>', badge(d["status"])]
                for d in due]
    mods = "".join(f"<h2>{e(g)}</h2>" + " &middot; ".join(
        f'<a href="/m/{x.key}">{e(x.label)}</a>' for x in ENTITIES if x.group == g and not x.parent) for g in GROUPS)
    body = (f'<p class="muted">KPIs as of {e(k["as_of"])}</p><div class="cards">{cards}</div>'
            f'<h2>Due within 14 days / overdue</h2>{table(["Record", "Module", "Date", "Due", "Status"], due_rows)}'
            f'<p><a href="/due">All due items &rarr;</a></p>{mods}')
    return ctx.render("Quality Dashboard", body)


def v_due(ctx: Ctx):
    days = int(ctx.req.query.get("days", 30) or 30)
    rows = [[f'<a href="/m/{d["module"]}/{d["id"]}">{e(d["record"])}</a>', e(d["label"]), human(d["field"]),
             f'<span class="{"overdue" if d["overdue"] else ""}">{e(d["due"])}</span>', badge(d["status"])]
            for d in due_items(ctx.svc, days)]
    form = (f'<form class="toolbar">Window (days) <input type="number" name="days" value="{days}">'
            '<button>Apply</button></form>')
    return ctx.render("Due & Overdue", form + table(["Record", "Module", "Date", "Due", "Status"], rows))


def v_module_list(ctx: Ctx, key: str):
    ent = _entity(key)
    q = ctx.req.query
    filters = {"status": q.get("status")} if ent.has_status else {}
    rows = ctx.svc.list(key, filters, q.get("q"))
    st = ""
    if ent.has_status:
        st = '<select name="status"><option value="">All statuses</option>' + "".join(
            f'<option value="{s}"{" selected" if q.get("status") == s else ""}>{human(s)}</option>'
            for s in ent.statuses) + "</select>"
    new = f'<a class="btn" href="/m/{key}/new">+ New</a>' if ctx.can(ent.perm_create) and not ent.parent else ""
    tb = (f'<form class="toolbar"><input name="q" placeholder="Search..." value="{e(q.get("q"))}">{st}'
          f'<button>Filter</button>{new}</form>')
    req = f'<p class="muted">Requirements: {e(ent.requirements)}</p>' if ent.requirements else ""
    return ctx.render(ent.label, req + tb + _record_table(ctx, ent, rows))


def _form(ctx: Ctx, ent: Entity, values: dict, action: str, submit: str, hidden: Optional[str] = None) -> str:
    retry = ctx.session.pop("form_retry", None)
    if retry:
        values = {**values, **{k: (",".join(v) if ent.field_names and k in ent.field_names
                                    and ent.field(k).kind == "multichoice" else v[-1]) for k, v in retry.items()
                               if k in ent.field_names}}
    ctl = "".join(field_input(f, values.get(f.name), _fk_options(ctx, f.ref) if f.kind == "fk" else None)
                  for f in ent.fields if not f.computed and f.name != hidden)
    hid = f'<input type="hidden" name="{hidden}" value="{e(values.get(hidden))}">' if hidden else ""
    return (f'<form method="post" action="{e(action)}" class="grid">{ctx.csrf}{hid}{ctl}'
            f'<div class="full"><button>{e(submit)}</button></div></form>')


def _form_data(ctx: Ctx, ent: Entity) -> dict:
    data = {}
    for f in ent.fields:
        if f.computed or f.name not in ctx.req.form_multi:
            if f.kind == "multichoice" and not f.computed:
                data[f.name] = ""
            continue
        vals = ctx.req.form_multi[f.name]
        data[f.name] = ",".join(vals) if f.kind == "multichoice" else vals[-1]
    return data


def v_module_new(ctx: Ctx, key: str):
    ent = _entity(key)
    if ctx.req.method == "POST":
        rec = ctx.svc.create(key, _form_data(ctx, ent), ctx.user.id)
        dest = (f"/m/{ent.parent[1]}/{rec[ent.parent[0]]}" if ent.parent and ctx.req.query.get("back") == "parent"
                else f"/m/{key}/{rec['id']}")
        return ctx.redirect(dest, ("ok", f"{ent.label} created: {ctx.svc.display(key, rec)}"))
    ctx.core.require_permission(ctx.user.id, ent.perm_create)
    values = {f.name: f.default for f in ent.fields}
    if ent.number_field and ent.number_prefix:
        values[ent.number_field] = ctx.svc.next_number(key)
    values.update({k: v for k, v in ctx.req.query.items() if k in ent.field_names})
    return ctx.render(f"New {ent.label}", _form(ctx, ent, values, ctx.req.path + (
        "?back=parent" if ent.parent and ctx.req.query.get(ent.parent[0]) else ""), "Create"))


def v_edit(ctx: Ctx, key: str, rid: str):
    ent = _entity(key)
    rec = ctx.svc.require(key, int(rid))
    if ctx.req.method == "POST":
        ctx.svc.update(key, int(rid), _form_data(ctx, ent), ctx.user.id, ctx.req.form.get("_reason") or None)
        return ctx.redirect(f"/m/{key}/{rid}", ("ok", "Saved."))
    ctx.core.require_permission(ctx.user.id, ent.perm_edit)
    return ctx.render(f"Edit {ctx.svc.display(key, rec)}", _form(ctx, ent, rec, ctx.req.path, "Save"))


def v_detail(ctx: Ctx, key: str, rid: str):
    ent = _entity(key)
    rec = ctx.svc.require(key, int(rid))
    rows = ""
    for f in ent.fields:
        v = rec.get(f.name)
        lbl = ctx.svc.label_for(f.ref, v) if f.kind == "fk" and v else None
        rows += f"<tr><th>{e(f.title)}</th><td>{format_value(ent, f, v, lbl)}</td></tr>"
    if ent.has_status:
        rows = f"<tr><th>Status</th><td>{badge(rec['status'])}</td></tr>" + rows
    rows += (f"<tr><th>Created</th><td>{e(rec.get('created_at'))} by user {e(rec.get('created_by'))}</td></tr>"
             f"<tr><th>Last updated</th><td>{e(rec.get('updated_at'))} by user {e(rec.get('updated_by'))}</td></tr>")
    actions = ""
    locked = ent.has_status and rec["status"] in ("closed", "obsolete", "retired", "completed")
    if ctx.can(ent.perm_edit) and not locked:
        actions += f'<a class="btn sec" href="/m/{key}/{rid}/edit">Edit</a> '
    if key == "spc_characteristics":
        actions += f'<a class="btn sec" href="/m/{key}/{rid}/chart">Control chart &amp; capability</a> '
    if key == "production_lots":
        actions += f'<a class="btn sec" href="/m/{key}/{rid}/trace">Traceability report</a> '
    if ent.parent:
        actions += f'<a class="btn sec" href="/m/{ent.parent[1]}/{rec[ent.parent[0]]}">Back to parent</a> '
    wf = ""
    if ent.has_status:
        for t in ctx.svc.available_transitions(key, int(rid), ctx.user.id):
            reason = (f'<input name="reason" placeholder="Reason (required)" required style="width:220px"> '
                      if t.reason_required else "")
            cls = " warn" if t.reason_required else ""
            wf += (f'<form method="post" action="/m/{key}/{rid}/transition">{ctx.csrf}'
                   f'<input type="hidden" name="target" value="{e(t.target)}">{reason}'
                   f'<button class="btn{cls}">{e(t.label)}</button></form>')
        wf = f'<h2>Workflow</h2><div class="actions">{wf or "<span class=muted>No actions available.</span>"}</div>'
    kids = ""
    for c in children_of(key):
        rows_c = ctx.svc.list(c.key, {c.parent[0]: int(rid)})
        add = (f' <a class="btn" href="{url(f"/m/{c.key}/new", **{c.parent[0]: rid})}">+ Add</a>'
               if ctx.can(c.perm_create) and not locked else "")
        kids += f"<h2>{e(c.label)} ({len(rows_c)}){add}</h2>" + _record_table(ctx, c, rows_c, c.parent[0])
    refs = ctx.svc.references_to(key, int(rid))
    if refs:
        ref_rows = [[e(r_ent.label), e(f.title), f'<a href="/m/{r_ent.key}/{r["id"]}">{e(ctx.svc.display(r_ent.key, r))}</a>',
                     badge(r.get("status"))] for r_ent, f, r in refs]
        kids += "<h2>Linked records</h2>" + table(["Module", "Via", "Record", "Status"], ref_rows)
    hist = ctx.core.get_audit_log_for_record(ent.table, int(rid))
    hist_rows = [[e(h.changed_at[:19]), e(h.action), e(h.changed_by), _diff(h.old_values, h.new_values), e(h.reason)]
                 for h in reversed(hist)]
    body = (f'<div class="toolbar">{actions}</div><table class="kv">{rows}</table>{wf}{kids}'
            f'<h2>History (audit trail)</h2>' + table(["When (UTC)", "Action", "User", "Changes", "Reason"], hist_rows))
    return ctx.render(f"{ent.label}: {ctx.svc.display(key, rec)}", body)


def _diff(old: Optional[str], new: Optional[str]) -> str:
    o, n = json.loads(old) if old else {}, json.loads(new) if new else {}
    parts = []
    for k in n:
        if k in ("created_at", "updated_at", "created_by", "updated_by", "id") or n[k] in (None, "") and k not in o:
            continue
        nv = str(n[k])[:60]
        parts.append(f"<b>{e(k)}</b>: {e(str(o[k])[:60]) + ' &rarr; ' if k in o else ''}{e(nv)}")
    return "<br>".join(parts)


def v_transition(ctx: Ctx, key: str, rid: str):
    if ctx.req.method != "POST":
        return None
    rec = ctx.svc.transition(key, int(rid), ctx.req.form.get("target", ""), ctx.user.id,
                             ctx.req.form.get("reason") or None)
    return ctx.redirect(f"/m/{key}/{rid}", ("ok", f"Status changed to {human(rec['status'])}."))


# ---- SPC chart (inline SVG) -------------------------------------------------

def _svg_chart(points: list, center, ucl, lcl, title: str, flagged: set, lsl=None, usl=None) -> str:
    vals = [p for p in points if p is not None]
    if not vals:
        return ""
    lines = [v for v in (center, ucl, lcl, lsl, usl) if v is not None]
    lo, hi = min(vals + lines), max(vals + lines)
    pad = (hi - lo) * 0.1 or 1
    lo, hi = lo - pad, hi + pad
    w, h, m = 760, 230, 50
    n = max(len(points) - 1, 1)
    x = lambda i: m + i * (w - m - 20) / n  # noqa: E731
    y = lambda v: 15 + (hi - v) * (h - 40) / (hi - lo)  # noqa: E731
    svg = f'<svg width="{w}" height="{h}" style="background:#fff;border:1px solid #dde3ea"><text x="8" y="12" font-size="11">{e(title)}</text>'
    for v, col, lbl in ((ucl, "#c0392b", "UCL"), (center, "#27ae60", "CL"), (lcl, "#c0392b", "LCL"),
                        (usl, "#8e44ad", "USL"), (lsl, "#8e44ad", "LSL")):
        if v is not None:
            dash = ' stroke-dasharray="5,4"' if lbl in ("UCL", "LCL", "USL", "LSL") else ""
            svg += (f'<line x1="{m}" x2="{w - 20}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{col}"{dash}/>'
                    f'<text x="2" y="{y(v) + 4:.1f}" font-size="10" fill="{col}">{lbl} {v:.4g}</text>')
    pts = [(x(i), y(p)) for i, p in enumerate(points) if p is not None]
    svg += '<polyline fill="none" stroke="#0b5cad" points="' + " ".join(f"{a:.1f},{b:.1f}" for a, b in pts) + '"/>'
    for i, p in enumerate(points):
        if p is not None:
            svg += f'<circle cx="{x(i):.1f}" cy="{y(p):.1f}" r="3.5" fill="{"#c0392b" if i in flagged else "#0b5cad"}"/>'
    return svg + "</svg>"


def v_spc_chart(ctx: Ctx, rid: str):
    char, rows, res = spc_analysis(ctx.svc, int(rid))
    flagged = {i for i, _ in res.violations}
    main_lbl = "X-bar" if res.chart_type == "xbar_r" else "Individuals"
    rng_lbl = "Range" if res.chart_type == "xbar_r" else "Moving range"
    body = f'<p><a href="/m/spc_characteristics/{rid}">&larr; Characteristic</a> &middot; '
    body += f'<a class="btn" href="{url("/m/spc_subgroups/new", characteristic_id=rid)}">+ Enter data</a></p>'
    if res.center is None:
        body += f'<p class="muted">At least 5 subgroups are required to calculate limits ({len(rows)} entered).</p>'
    body += _svg_chart(res.points, res.center, res.ucl, res.lcl, f"{main_lbl} chart", flagged,
                       char["lsl"] if res.chart_type == "i_mr" else None, char["usl"] if res.chart_type == "i_mr" else None)
    body += "<br>" + _svg_chart(res.ranges, res.r_bar, res.r_ucl, res.r_lcl, f"{rng_lbl} chart", set())
    cpk_ok = res.cpk is not None and res.cpk >= (char["min_cpk"] or 1.33)
    stats = [("Subgroups / values", f"{len(rows)} / {res.total_values}"), ("Center line", res.center),
             ("UCL / LCL", f"{res.ucl} / {res.lcl}"), ("R-bar / MR-bar", res.r_bar),
             ("Sigma (within / overall)", f"{res.sigma_within} / {res.sigma_overall}"),
             ("Cp / Cpk", f"{res.cp} / {res.cpk}"), ("Pp / Ppk", f"{res.pp} / {res.ppk}"),
             ("Required Cpk", char["min_cpk"]), ("Capable?", "Yes" if cpk_ok else "No" if res.cpk is not None else "-"),
             ("Values out of spec", res.out_of_spec),
             ("Process in control?", "Yes" if res.in_control else "No" if res.center is not None else "-")]
    body += '<h2>Statistics</h2><table class="kv">' + "".join(f"<tr><th>{e(a)}</th><td>{e(b)}</td></tr>" for a, b in stats) + "</table>"
    if res.violations:
        body += "<h2>Out-of-control signals (SP-03) - follow reaction plan</h2>" + table(
            ["Point", "Sample time", "Rule"],
            [[str(i + 1), e(rows[i]["sample_time"]) if res.chart_type == "xbar_r" and i < len(rows) else "", e(r)]
             for i, r in res.violations])
    return ctx.render(f"SPC: {char['char_code']} {char['name']} ({char['lsl']} - {char['usl']} {char['unit']})", body)


def v_trace(ctx: Ctx, rid: str):
    t = lot_trace(ctx.svc, int(rid))
    lot = t["lot"]
    body = (f'<table class="kv"><tr><th>Lot</th><td><a href="/m/production_lots/{rid}">{e(lot["lot_number"])}</a> {badge(lot["status"])}</td></tr>'
            f'<tr><th>Product</th><td>{e(ctx.svc.display("products", t["product"]))}</td></tr>'
            f'<tr><th>Produced</th><td>{e(lot["production_date"])} line {e(lot["production_line"])} shift {e(lot["shift"])} qty {e(lot["quantity_produced"])}</td></tr>'
            f'<tr><th>Material lots (upstream)</th><td><pre>{e(lot["material_lots"])}</pre></td></tr>'
            f'<tr><th>Equipment used</th><td><pre>{e(lot["equipment_used"])}</pre></td></tr>'
            f'<tr><th>Control plan</th><td>{e(ctx.svc.display("control_plans", t["control_plan"]))}</td></tr></table>')
    for k in ("nonconformances", "complaints", "fai_reports", "spc_subgroups"):
        body += f"<h2>{e(ENTITY_MAP[k].label)}</h2>" + _record_table(ctx, ENTITY_MAP[k], t[k])
    return ctx.render(f"Traceability: lot {lot['lot_number']}", body)


# ---- Admin -----------------------------------------------------------------

def v_audit_log(ctx: Ctx):
    ctx.core.require_permission(ctx.user.id, "view_audit_log")
    q = ctx.req.query
    sql, params = "SELECT * FROM audit_log WHERE 1=1", []
    if q.get("table"):
        sql += " AND table_name = ?"
        params.append(q["table"])
    if q.get("user"):
        sql += " AND changed_by = ?"
        params.append(q["user"])
    rows = ctx.svc.conn.execute(sql + " ORDER BY id DESC LIMIT 300", params).fetchall()
    tables = sorted({x.table for x in ENTITIES} | {"users"})
    sel = '<select name="table"><option value="">All modules</option>' + "".join(
        f'<option{" selected" if q.get("table") == t else ""}>{t}</option>' for t in tables) + "</select>"
    tb = f'<form class="toolbar">{sel}<input name="user" placeholder="User id" value="{e(q.get("user"))}"><button>Filter</button></form>'
    data = []
    key_by_table = {x.table: x.key for x in ENTITIES}
    for r in rows:
        link = (f'<a href="/m/{key_by_table[r["table_name"]]}/{r["record_id"]}">{e(r["table_name"])} #{r["record_id"]}</a>'
                if r["table_name"] in key_by_table else f'{e(r["table_name"])} #{r["record_id"]}')
        data.append([e(r["id"]), e(r["changed_at"][:19]), e(r["action"]), link, e(r["changed_by"]),
                     _diff(r["old_values"], r["new_values"]), e(r["reason"])])
    return ctx.render("Audit Trail (immutable)", tb + table(["#", "When (UTC)", "Action", "Record", "User", "Changes", "Reason"], data))


def v_users(ctx: Ctx):
    if ctx.req.method == "POST":
        f = ctx.req.form
        if f.get("deactivate"):
            ctx.core.require_permission(ctx.user.id, "create_user")
            ctx.core.deactivate_user(int(f["deactivate"]), ctx.user.id)
            return ctx.redirect("/users", ("ok", "User deactivated."))
        if len(f.get("password", "")) < 8:
            raise ValueError("Password must be at least 8 characters")
        u = ctx.core.register_user(f.get("username", "").strip(), f.get("email", "").strip(),
                                   f["password"], f.get("role", ""), ctx.user.id)
        return ctx.redirect("/users", ("ok", f"User {u.username} created."))
    ctx.core.require_permission(ctx.user.id, "read_users")
    admin = ctx.can("create_user")
    rows = []
    for u in ctx.core.list_users():
        btn = (f'<form method="post">{ctx.csrf}<input type="hidden" name="deactivate" value="{u.id}">'
               f'<button class="btn warn">Deactivate</button></form>' if admin and u.is_active and u.id != ctx.user.id else "")
        rows.append([e(u.id), e(u.username), e(u.email), human(u.role), "Yes" if u.is_active else "No", btn])
    body = table(["#", "Username", "Email", "Role", "Active", ""], rows)
    if admin:
        roles = "".join(f'<option value="{r}">{human(r)}</option>' for r in VALID_ROLES)
        body += (f'<h2>Add user</h2><form method="post" class="grid">{ctx.csrf}'
                 '<div><label>Username *</label><input name="username" required></div>'
                 '<div><label>Email *</label><input type="email" name="email" required></div>'
                 '<div><label>Password * (min 8)</label><input type="password" name="password" required minlength="8"></div>'
                 f'<div><label>Role *</label><select name="role">{roles}</select></div>'
                 '<div class="full"><button>Create user</button></div></form>')
    return ctx.render("Users", body)
