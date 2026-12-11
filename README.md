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