# Architecture

This directory contains system architecture and design documents for the
Automotive QMS.

- `system_architecture.md` — component model, data flow, and design decisions

The design favors a layered, testable Python package with a clear separation
between domain models, persistence, and command-line interface.