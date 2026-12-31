# Family tree ? development foundation

This repository is an **incomplete development implementation** of `FAMILY_TREE_REQUIREMENTS.md`. It is not ready for production or internet exposure. Do not enter sensitive family information yet. There is no rate limiting, production deployment, or PDF export. The registration form also exposes whether a username is already in use.

Implemented so far: Django accounts with inactive registrations, administrative activation, person records and partial dates, parentage and partnerships, relationship editing, a searchable people list, linked person pages, and private photo uploads. All logged-in active users can read and edit every record, including medical history and photos. Django's administration can enable or disable accounts and its user action can revoke selected users' current database sessions. Administrators can remove a pending user to reject the request. Disabling an account blocks its existing sessions on the next request.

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

The default database is `data/db.sqlite3`; set `DATA_DIR` to choose a different private directory. `DATA_DIR` does not change the secret file path; use `SECRET_KEY_FILE` for that. The default data directory and `.env` are ignored by Git. Browse to `http://127.0.0.1:8000/`; the development server and debug mode must not be exposed publicly.

Use `/admin/` to inspect pending users (inactive), activate approved users, or delete rejected accounts. The first administrator is created only through the local command above. For local account recovery, use `python manage.py changepassword <username>` from a trusted shell.

Run checks with `python manage.py test` and `python manage.py check`. The migration is versioned. Back up the database using SQLite's online backup API or while the app is stopped; keep the backup encrypted and access-controlled. A complete backup/restore procedure and restore test are still required before use with real data.

## Family tree and names

The application is in draft: schema changes may require a fresh database, and upgrades from older draft schemas are not supported. The current initial migration uses first, middle, and last name fields; each person needs at least one name part.

If you have a database created with an older draft schema, start with a new database directory rather than running the rewritten initial migration against it. For example, in Git Bash:

```bash
draft_dir="$(mktemp -d "$PWD/data/draft-XXXXXX")"
export DATA_DIR="$(cygpath -w "$draft_dir")"
python manage.py migrate
python manage.py createsuperuser
```

The new database starts empty, including accounts. Keep `DATA_DIR` set when starting the app; the existing database is not changed by these commands. Save the printed value with `printf '%s\n' "$DATA_DIR"` if you want to reuse the same directory in a later terminal. The secret key remains at `data/secret_key` unless `SECRET_KEY_FILE` is set separately.

On the Family tree page, use **Link myself to a person** to choose your own default focal person. When linked, the initial view includes that person's ancestors, descendants and their immediate partners. Without a link, the initial view shows everyone. Ctrl-click a person (Command-click on Mac) to add or remove a focal person; clearing all focal people shows everyone. Click a person for details and a link to their full record. On touch devices, tap a person and use the focal action in their details. Drag to pan and scroll or pinch to zoom. With the tree focused, the arrow keys pan, + and − zoom, 0 fits the tree, C centers the focal people, and A and D toggle ancestors and descendants. Tab to the keyboard person selector for an alternative to clicking nodes; relationship descriptions are available to screen readers. The **Tree shortcuts** disclosure on the page lists these controls.

### Photos

Run `python manage.py migrate` to add the photo and thumbnail-framing fields. On a person's page, upload photos individually, choose a primary photo, or delete a photo after confirmation. After upload, adjust the circular thumbnail with the preview, position sliders, and zoom slider; use **Adjust thumbnail** to change it later. The full stored photo is unaffected by framing. The first photo becomes primary; deleting a primary photo promotes the oldest remaining photo. Primary thumbnails appear on ribbon-style tree cards. All approved users can view and edit all photos. Photo and thumbnail URLs require an active, authenticated account.

The app accepts JPEG and non-animated PNG images of up to 5 MiB and 20 megapixels. It validates file contents, applies EXIF orientation, strips metadata and color profiles, and re-encodes the image (JPEG quality 90 or RGBA PNG). The uploaded original is not retained. Round 256-pixel PNG thumbnails are generated and cached on demand from the saved framing settings. Photos and cached thumbnails are stored under `DATA_DIR/photos` with generated filenames, outside static files. Restrict access to that directory and include it with the SQLite database in protected backups. A database restore without the corresponding photos will leave missing images.

Photo files are removed after the database deletion commits. If the filesystem rejects removal, the app logs a generic warning and the operator must remove the orphan from private storage. An unexpected process or storage failure can also leave an orphan; file/database reconciliation and a tested backup/restore procedure remain outstanding.

### Load a family seed

The seed file `tree/seed_data/family_seed.json` is version controlled and contains personal family information, including dates of birth. After initializing a fresh database, load it with:

```bash
python manage.py seed_family
```

To load another file, pass its path: `python manage.py seed_family path/to/file.json`. The loader accepts a JSON object with `people`, `parentages`, and `partnerships` lists. Each person needs a unique positive numeric `id` and at least one name part; relationships refer to those IDs. These explicit IDs are used when seeding; IDs for people added through the application are generated automatically. Each person may have a `maiden_name` and an `aliases` list. Parentage `kind` and partnership `status` may be supplied; omitted values are unknown. Invalid data rolls back the entire load. The command refuses to run if any people already exist, so it cannot silently overwrite or duplicate a tree. It does not create accounts or associate them with people; use the tree page to link your account afterward.

The visualization uses the locally bundled [Cytoscape.js 3.35.1](https://js.cytoscape.org/), licensed under MIT (see `tree/static/tree/vendor/cytoscape-LICENSE.txt`). Its general graph rendering supports multiple parents and partnerships; this initial generation-based layout is intended for small trees and can produce crossing lines or separated partners for complex relationships. Filter to a smaller scope and use the text list to inspect connections. The tree has not yet been validated with large datasets or assistive technologies.

Children with multiple visible recorded parents branch from a shared parent line; a single visible parent connects directly to the child. A shared line without a recorded partnership represents co-parentage, not a presumed partnership. If Node.js is available, run `node --test tree/tests_js/*.test.js` to check the tree layout and interactions.

## Outstanding work

1. Implement persistent cross-process registration and login throttling, generic registration responses, production cookie/proxy settings, deployment checks, and review all security requirements.
2. Verify photo uploads and thumbnails in desktop and mobile browsers, add file/database reconciliation, and test backup and restoration of photos.
3. Improve the tree layout for complex partner relationships and validate large-tree performance and accessibility.
4. Implement authorized WeasyPrint PDF export with explicit sensitive-field options, a restricted resource fetcher, pagination, and tests.
5. Add Docker Compose, a non-root production image with pinned dependencies and PDF libraries, localhost binding, TLS proxy instructions, configuration validation, and storage initialization.
6. Finish backup/restore tooling and tests, migration/upgrade guidance, operational security documentation, and broader acceptance tests.
7. Harden relationship validation: direct ORM writes can bypass it, and concurrent writes are not serialized for cycle checking.

No deployment, backup restore, PDF, or full browser acceptance tests have yet been performed.
