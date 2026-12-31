# Family Tree Application Requirements

Status: draft · Version: 1.0

While status is draft there is no need to maintain migration capability through upgrades. Breaking changes are allowed and the database can be cleared as needed.

## Purpose and maintenance

Build a self-hosted, interactive family history application for a personal Git repository. This document is the source of truth for product requirements. When it changes, Codex should compare the new requirements with the existing implementation, make the necessary compatible changes, add or update meaningful tests, and document migrations and any new configuration. Record unresolved decisions here; do not silently discard existing data. Keep setup and operational documentation current in the application repository's README.

The visual layout should be a **pedigree-style family tree**.

## Visual style

Apply this style consistently when creating or updating application pages and shared components:

- Use sage as the dominant color, charcoal as the secondary color, and terracotta as an accent. Favor muted, natural shades and a warm, welcoming family-history aesthetic.
- Use `tree/static/tree/images/tree-of-life.png` as the canonical logo throughout the application. It is a transparent-background adaptation of the owner's supplied tree-of-life image. Keep it recognizable at small sizes and consistent with the palette.
- Apply a subtle warm paper-grain texture across the main page canvas. The texture should remain understated and not interfere with reading or controls.
- Frame content cards with delicate botanical leaf borders that match the palette. Keep the decoration light enough that content remains the focus.
- Maintain readable contrast, visible keyboard focus, accessible controls and responsive layouts on desktop and mobile. Decorative texture and borders should not convey information or interfere with interaction.

## Technology choice

Use **Python and Django** for the application, with Django templates and JavaScript for the interactive tree. Django provides integrated authentication, administration, database migrations and security protections while allowing a single deployable application. Use a supported, security-patched Django release and a compatible supported Python version; pin dependencies and update them regularly. Implement account approval and application-specific authorization explicitly rather than assuming the framework provides them automatically.

Use SQLite for structured data and local persistent storage for images. Use a maintained JavaScript visualization library suitable for interactive pedigree layouts, chosen during implementation after verifying its license and support for the relationship requirements. Generate PDFs server-side with WeasyPrint, packaging its native libraries and fonts in the Docker image. Ensure PDF rendering cannot fetch arbitrary external resources. Use a production WSGI server behind the HTTPS reverse proxy or tunnel, not Django's development server. Run Django's deployment checks and address applicable findings before exposure.

Django's built-in SQLite support avoids a separate database service; SQLite is suitable for the expected small, self-hosted deployment. Concurrent writes and larger installations are not expected. Docker packages Python and PDF dependencies so they do not need separate installation on the host.

## Operating model

- Run on the owner's computer or a small self-hosted server, with access from the internet. Support modern desktop and mobile browsers.
- Minimize prerequisites. Use a single Django application service with an embedded SQLite database and local filesystem image storage. Explain the stack in the README. No separately installed database server should be required.
- Provide one documented startup command, preferably through Docker Compose with Docker as the only major prerequisite. Initialize the database, apply versioned migrations, and create required storage directories automatically. Persist data outside the container. Startup must not overwrite existing data, expose secrets, or install unpinned software from untrusted sources. Document an alternative local development workflow.
- Provide a configuration example with safe defaults, validation and clear startup errors. Never commit credentials, generated secrets, databases, backups or uploads. Document persistent volumes, upgrades, rollback limitations, backups, and restoration; test restoring a backup. Backups must include both database and images and be protected as sensitive information.

## Users and permissions

- Visitors may request an account with a username or email and password. New accounts remain pending and cannot access family data until an administrator approves them. Show a neutral status message and allow the administrator to list, approve, reject, disable and revoke accounts and sessions. Registration must not grant administrative access.
- Securely bootstrap the first administrator using a one-time local setup procedure; never ship default credentials. Prevent subsequent unauthenticated administrator creation. Document account recovery and how the owner discovers pending requests without requiring an external email service.
- Approved users can view and edit the shared tree, including people, relationships and images. Administrators additionally manage accounts. There is no anonymous access to family records, images or exports. Enforce authorization server-side on every request, including direct image and PDF URLs. Document that all approved users can see sensitive medical data; finer-grained permissions are a future enhancement.
- Provide login, logout, session expiration and session revocation. Use a vetted password hashing implementation with modern parameters, secure cookies, login and registration throttling, and generic authentication errors. Never log passwords or secrets.

## People and relationships

- Create, view, edit and delete people, with confirmation before deletion and a clear explanation of effects on relationships and photos. Validate input and use transactions where appropriate.
- Support first, middle, and last names, a maiden name and multiple aliases, biography, birth and death dates, life status, cause of death, birth location, medical history, photos, and notes. Use automatically generated numeric database IDs. Dates can be unknown or partial (year, month and year, or full date); do not invent missing values. Allow a person to be recorded as deceased when their death date is unknown. Death information may be unknown. Handle living people and missing photographs gracefully.
- Model people and relationships separately. Support parent–child and partner relationships, multiple partners, adoption or other parentage types, and unknown parents. Record partnership status, including married, divorced, and unknown, without assuming a partnership is a marriage. Allow editing and removal without duplicating people. Prevent self-relationships, duplicate relationships and ancestry cycles; allow incomplete family information. Do not assume gender, marriage, or exactly two parents.
- Provide a searchable, sortable people list and a dedicated page for each person containing their details, photos and linked relatives. Make it easy to navigate back to the tree. Clearly distinguish unknown values from empty fields.
- Allow multiple image uploads per person, selection of a primary image, and deletion with confirmation. Preserve original images or document any transformations; generate round thumbnails for the tree. Provide an interactive preview with positioning and zoom controls so users can frame each thumbnail without changing the full photo. Validate file contents and size, accept only explicitly supported image formats, safely decode and re-encode images, strip metadata where practical, generate server-side filenames, and store uploads outside executable and public static directories. Serve them only through authorized routes.

## Tree and export

- Display an interactive pedigree-style tree with parent–child connections and partners, handling multiple branches and incomplete data. Each node shows the person's name on a ribbon-style nameplate, birth and death years when known, and a round primary thumbnail when available. If both birth and death dates are unknown, show neither. Selecting a node opens a summary tile with a link to the person's dedicated page. Do not display relationship labels on lines. Use most of the page for the tree and do not show a people or relationship list beneath it. Provide pan, zoom, center, and reset using keyboard and mouse or touch gestures rather than toolbar buttons. Ensure text alternatives and accessible interaction.
- Where a child has multiple visible recorded parents, connect the child to a shared line joining those parents, using the partnership line when there is a recorded partnership. A child with one visible parent connects directly to that parent; do not infer a partnership when none is recorded.
- Allow users to select multiple focal people using Ctrl-click (Command-click on macOS), and remove them the same way. With no focal people selected, show everyone. Allow equivalent keyboard and touch interaction. Independently toggle ancestor and descendant inclusion with keyboard shortcuts. Clearly indicate when branches are omitted or collapsed. The layout must remain understandable for multiple partners, adoption and missing dates or parents; document any scale limits.
- Allow each approved user to link their account to a person. When linked, center the initial tree on that person and include their ancestors and descendants by default. Include immediate partners of included people for relationship context.
- Generate a downloadable PDF for a selected person and their family tree, including a readable tree and a configurable selection of person details and photos. Make inclusion of medical history and cause of death explicit, defaulting to excluded. Include the selected scope and generation date. Paginate or tile large trees with legible labels; do not silently truncate. Generate exports on the server without relying on external services, authorize every export, and avoid retaining generated files longer than needed.

## Security and privacy

- Treat all family data, particularly medical history and information about living people, as sensitive. Use TLS for all public traffic through a documented, maintained reverse proxy or secure tunnel. Bind the application to localhost by default; document trusted proxy configuration, HTTPS, firewall and exposure steps. Do not claim that running the application alone makes it safe to expose publicly.
- Use established framework protections against SQL injection, cross-site scripting, cross-site request forgery, session fixation and unsafe redirects. Set appropriate security headers, strict cookie settings and upload/request limits. Validate all input on the server and escape displayed content. Do not render arbitrary user-supplied HTML or execute uploaded content.
- Keep secrets in environment variables or protected local files, separate from source control. Document key generation and rotation. Use least-privilege filesystem permissions and a non-root container where practical. Pin dependencies and provide an update and vulnerability-check process.
- Avoid sensitive data in application logs, errors, URLs and client-side storage. Provide actionable operational errors without exposing stack traces to users. Disable debug mode in production. Document the owner's responsibility to secure the host, protect backups, obtain appropriate consent and maintain updates.

## Acceptance and delivery

- A fresh installation following the README starts with one documented command, initializes storage and allows secure administrator setup. Restarting and upgrading preserve people, relationships, images and accounts.
- A registration stays pending until approved; unapproved, disabled and unauthenticated users cannot access records, images, APIs or exports. Administrators can revoke access.
- Create a multi-generation tree with incomplete dates, multiple partners and an adopted child; navigate its nodes and person pages on desktop and mobile, and verify the displayed data persists after restart.
- Upload, display and delete images; reject unsupported, malformed and oversized uploads. Export a legible PDF and verify sensitive fields are excluded by default and included only when selected.
- Test core authorization, input validation, relationships, migrations, image handling and PDF generation, plus backup and restore. Document how to run checks, known limitations and any outstanding decisions.

## Future decisions

Per-person or field-level permissions, private trees, invitations, email notifications, data import/interchange and audit history are out of scope for the initial version unless added to this document. Clarify the PDF scope with the owner as needed.
