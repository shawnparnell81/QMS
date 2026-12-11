"""Command-line interface for the Automotive QMS."""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from qms.core import QMSCore
from qms.database import QMSDatabase


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qms", description="Automotive Quality Management System"
    )
    sub = parser.add_subparsers(dest="command")

    # init-db
    sub.add_parser("init-db", help="initialize the database schema")

    # new-nc
    p_nc = sub.add_parser("new-nc", help="create a nonconformance")
    p_nc.add_argument("--number", required=True)
    p_nc.add_argument("--title", required=True)
    p_nc.add_argument("--description", required=True)
    p_nc.add_argument("--severity", choices=["minor", "major", "critical"], required=True)
    p_nc.add_argument("--responsible")
    p_nc.add_argument("--product")
    p_nc.add_argument("--process")

    # close-nc
    p_close = sub.add_parser("close-nc", help="close a nonconformance by id")
    p_close.add_argument("--id", type=int, required=True)

    # list-nc
    sub.add_parser("list-nc", help="list nonconformances")

    # new-capa
    p_capa = sub.add_parser("new-capa", help="create a CAPA")
    p_capa.add_argument("--number", required=True)
    p_capa.add_argument("--title", required=True)
    p_capa.add_argument("--description", required=True)
    p_capa.add_argument("--related-nc", type=int)
    p_capa.add_argument("--responsible")

    # new-doc
    p_doc = sub.add_parser("new-doc", help="create a controlled document")
    p_doc.add_argument("--number", required=True)
    p_doc.add_argument("--title", required=True)
    p_doc.add_argument("--revision", required=True)
    p_doc.add_argument("--owner")

    # new-audit
    p_audit = sub.add_parser("new-audit", help="create an audit")
    p_audit.add_argument("--number", required=True)
    p_audit.add_argument("--title", required=True)
    p_audit.add_argument("--type", choices=["internal", "supplier", "customer"], required=True)
    p_audit.add_argument("--auditor")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    db = QMSDatabase()
    try:
        core = QMSCore(db)

        if args.command == "init-db":
            db.init_schema()
            print(f"Database initialized at {db.db_path}")
            return 0

        if args.command == "new-nc":
            nc = core.create_nonconformance(
                nc_number=args.number,
                title=args.title,
                description=args.description,
                severity=args.severity,
                responsible=args.responsible,
                product=args.product,
                process=args.process,
            )
            print(f"Created nonconformance #{nc.id} ({nc.nc_number})")
            return 0

        if args.command == "close-nc":
            ok = core.close_nonconformance(args.id)
            print(f"Nonconformance #{args.id} closed: {ok}")
            return 0

        if args.command == "list-nc":
            for nc in core.list_nonconformances():
                print(f"#{nc.id} [{nc.nc_number}] {nc.title} ({nc.severity}, {nc.status})")
            return 0

        if args.command == "new-capa":
            capa = core.create_capa(
                capa_number=args.number,
                title=args.title,
                description=args.description,
                related_nc_id=args.related_nc,
                responsible=args.responsible,
            )
            print(f"Created CAPA #{capa.id} ({capa.capa_number})")
            return 0

        if args.command == "new-doc":
            doc = core.create_document(
                doc_number=args.number,
                title=args.title,
                revision=args.revision,
                owner=args.owner,
            )
            print(f"Created document #{doc.id} ({doc.doc_number} rev {doc.revision})")
            return 0

        if args.command == "new-audit":
            audit = core.create_audit(
                audit_number=args.number,
                title=args.title,
                audit_type=args.type,
                auditor=args.auditor,
            )
            print(f"Created audit #{audit.id} ({audit.audit_number})")
            return 0

        parser.print_help()
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
