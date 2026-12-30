# Family tree ? development foundation

This repository is an **incomplete development implementation** of `FAMILY_TREE_REQUIREMENTS.md`. It is not ready for production or internet exposure. Do not enter sensitive family information yet. There is no rate limiting, production deployment, private image handling, tree visualization, or PDF export. The registration form also exposes whether a username is already in use.

Implemented so far: Django accounts with inactive registrations, administrative activation, person records and partial dates, parentage and partnerships, relationship editing, a searchable people list, and linked person pages. All logged-in active users can read and edit every record, including medical history. Django's administration can enable or disable accounts and its user action can revoke selected users' current database sessions. Administrators can remove a pending user to reject the request. Disabling an account blocks its existing sessions on the next request.

## Local development only

Use Python 3.14 and install the pinned packages into a virtual environment. This example uses Git Bash on Windows:

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
mkdir -p data
python -c "import secrets; from pathlib import Path; p = Path('data/secret_key'); p.open('x', encoding='utf-8').write(secrets.token_urlsafe(64))"
export DEBUG=1
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

The key-generation command is a one-time step: it refuses to overwrite an existing key. Django reads `data/secret_key` on startup; set `SECRET_KEY_FILE` to an absolute path to use a different file, such as a read-only mounted secret. Restrict that file's permissions to your account and the application process. The default `data/` directory is ignored by Git; a custom secret file must also be kept outside version control. Keep a protected backup of the key separately from source control. Rotating or losing it invalidates existing sessions and can invalidate other Django-signed values.

This refuses to overwrite an existing file. If the old key is unavailable, generate a new one using the command above and expect existing sessions and signed values to become invalid.

The default database is `data/db.sqlite3`; set `DATA_DIR` to choose a different private directory. `DATA_DIR` does not change the secret file path; use `SECRET_KEY_FILE` for that. The default data directory and `.env` are ignored by Git. Browse to `http://127.0.0.1:8000/`; the development server and debug mode must not be exposed publicly.

Use `/admin/` to inspect pending users (inactive), activate approved users, or delete rejected accounts. The first administrator is created only through the local command above. For local account recovery, use `python manage.py changepassword <username>` from a trusted shell.

Run checks with `python manage.py test` and `python manage.py check`. The migration is versioned. Back up the database using SQLite's online backup API or while the app is stopped; keep the backup encrypted and access-controlled. A complete backup/restore procedure and restore test are still required before use with real data.

## Outstanding work

- Implement persistent cross-process registration and login throttling, generic registration responses, production cookie/proxy settings, deployment checks, and review all security requirements.
- Add private validated image uploads, thumbnails, primary selection, authorized serving and deletion.
- Select and integrate a maintained pedigree-capable visualization library, scope selection, accessible navigation, and large-tree handling.
- Implement authorized WeasyPrint PDF export with explicit sensitive-field options, a restricted resource fetcher, pagination, and tests.
- Add Docker Compose, a non-root production image with pinned dependencies and PDF libraries, localhost binding, TLS proxy instructions, configuration validation, and storage initialization.
- Finish backup/restore tooling and tests, migration/upgrade guidance, operational security documentation, and broader acceptance tests.
- Relationship validation currently runs in forms/admin, but direct ORM writes can bypass it, and concurrent writes are not serialized for cycle checking. Harden this before accepting real data.

No deployment, backup restore, image, PDF, or browser acceptance tests have yet been performed.
