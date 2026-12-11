# System Architecture

## Overview

Automotive-QMS is a Python package organized as:

```
src/qms/
    __init__.py    # package entry point and version
    models.py      # domain data models (dataclasses)
    database.py    # persistence layer (SQLite)
    core.py        # business logic / use cases
    cli.py         # command-line interface
    __main__.py    # `python -m qms` support
tests/             # automated test suite
```

## Layers

1. **Domain models** (`models.py`) — plain dataclasses representing QMS
   entities (Nonconformance, CAPA, Document, Audit, Finding). No framework
   dependencies.
2. **Persistence** (`database.py`) — SQLite-backed repository that stores and
   retrieves domain models.
3. **Business logic** (`core.py`) — use cases such as creating a nonconformance,
   opening a CAPA, recording an audit finding. Orchestrates models + database.
4. **Interface** (`cli.py`) — thin command-line front end over `core`.

## Technology

- Language: Python 3.10+
- Persistence: SQLite (single file, zero-config, suitable for embedded/offline
  automotive quality records)
- Testing: pytest (dev), unittest-compatible

## Design principles

- Domain models are independent of persistence.
- All data access goes through the repository layer.
- Business rules are encapsulated in `core` and covered by tests.