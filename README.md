# Automotive-QMS

Automotive Quality Management System (QMS).

A Quality Management System tailored for automotive product development,
supporting processes such as nonconformance management, corrective and
preventive action (CAPA), document control, and audit management — aligned
with automotive quality practices (e.g. ISO 9001, IATF 16949, ISO 26262).

## Directory layout

```
docs/            # Project documentation
requirements/    # Python dependency requirements
architecture/    # System architecture and design documents
database/        # Database schema and migration scripts
src/             # Application source code
tests/           # Automated test suite
```

## Getting started

```bash
# Create a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements/base.txt
pip install -r requirements/dev.txt

# Run the test suite
python -m pytest tests/
# or
python -m unittest discover -s tests

# Initialize the database
python -m qms init-db

# Run the CLI
python -m qms --help
```

## License

MIT
## Full QMS for an automotive aftermarket parts manufacturer / supplier

Scope: quality management only. **Shipping, receiving, inventory and warehouse are intentionally excluded.**

| Area | Modules |
|---|---|
| Master data | Customers (CSRs), Products/Parts (fitment, OE cross-ref, safety-critical) |
| Supplier quality | Suppliers (approval workflow), Scorecards (auto A-D rating), SCARs (staged 8D) |
| Problem solving | NCR + MRB dispositions, CAPA/8D + actions, Customer complaints & warranty |
| Product development | APQP (gates), PPAP (level-based element check), PFMEA (RPN + AP), Control plans, Change requests |
| Production quality | Production lots (traceability, quality hold), FAI, SPC (X-bar/R, I-MR, Cp/Cpk, run rules) |
| Resources | Gauges & calibration, Training courses & records (expiry) |
| QMS system | Document control (revisions), Audits & findings, Management review (auto KPI snapshot) |

Enforced rules include: no product release without approved PPAP; PFMEA release needs actions on high-AP items; control plans must cover SC/CC and high-risk PFMEA items; NCR closure needs a full MRB disposition, a customer-approval reference for use-as-is/repair, and a CAPA if major/critical; CAPA closure needs a root cause, verified actions and an effectiveness check; out-of-calibration gauges can't be used; out-of-spec SPC data automatically raises an NCR; lot release needs an active product, an approved FAI and no open NCRs. Every change is permission-checked and written to the immutable audit trail.

```bash
export PYTHONPATH=src
python -m qms --db-path qms.db seed-demo      # demo users, password ChangeMe123!
python -m qms --db-path qms.db serve --port 8000   # web UI at http://127.0.0.1:8000
python -m qms --db-path qms.db modules | kpis | due | spc 1
python -m qms --db-path qms.db create complaints title=... customer_id=1 ... --user 3
python -m qms --db-path qms.db transition capas 1 in_progress --user 2
```

No third-party dependencies (Python 3.10+ standard library and SQLite only).
