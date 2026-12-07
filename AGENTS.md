# AGENTS.md
# Instructions for AI Coding Agents

This file defines the project-wide working rules for GitHub Copilot and other coding agents working in this repository.

## 1. Project Identity

Project: **AI-TOOLS — Cybersecurity Web Audit Platform**

The product is a simple, professional web interface around the existing passive Python WebAudit engine. The primary user workflow is:

**Enter URL → Start Audit → View Findings → Optional AI Analysis → Generate Report → Download.**

The product must remain focused. Avoid overengineering, speculative features, and unnecessary infrastructure.

The product requirements are defined in `PRD.md`. If an implementation request conflicts with the PRD, stop and ask for clarification rather than silently changing product scope.

## 2. Existing Project Structure

The existing scanner is located at:

```text
tools/webaudit/
├── __init__.py
├── ai.py
├── cli.py
├── engine.py
├── report.py
├── requirements.txt
├── README.md
└── hasil/
```

Existing responsibilities:
- `engine.py`: passive web assessment and findings.
- `report.py`: DOCX report generation.
- `ai.py`: existing AI narrative integration; inspect before changing.
- `cli.py`: existing command-line interface.
- `__init__.py`: public exports.
- `requirements.txt`: existing scanner dependencies.
- `README.md`: existing usage documentation.
- `hasil/`: generated audit outputs; treat as local/generated data, not source code.

The repository may also contain local `.venv/`, `.commandcode/`, Python caches, and audit output files. These are not application source modules.

Do not assume a file's implementation from its name. Read the actual source before modifying or integrating it.

## 3. Non-Negotiable Preservation Rules

1. Reuse the existing WebAudit engine and report generator.
2. Do not create a second scanner that duplicates existing checks.
3. Do not delete, rename, or move existing files unless the user explicitly approves.
4. Do not rewrite existing modules wholesale when a small adapter or targeted change is sufficient.
5. Preserve the existing CLI behavior and public functions where practical.
6. Before changing an existing module, inspect its callers, data structures, tests, and documented behavior.
7. Do not overwrite existing audit reports or user data.
8. Do not remove existing functionality merely to simplify integration.
9. Keep changes small, reviewable, and reversible.
10. If the requested change could break backward compatibility, explain the impact and request approval.
11. Preserve the existing HTTP/HTTPS handling, CLI defaults, and public behavior unless a change is necessary for the approved SSRF requirements.
12. Changes to the existing engine are permitted when necessary to meet SSRF requirements. Prefer reuse of existing code, preserve all existing checks, and add regression tests. Do not enable web-triggered audits until end-to-end SSRF protection for every outbound request and redirect is implemented and tested. Changes beyond this SSRF scope, or changes that break other public behavior, require approval.

## 4. Agreed Technology Direction

Use the following direction unless the user approves a change:
- Python backend: FastAPI.
- Templates: Jinja2.
- Progressive page interactions: HTMX.
- Styling: Tailwind CSS.
- Reverse proxy: Nginx.
- Local runtime: Docker Engine + Docker Compose.
- Initial database: SQLite.
- Existing audit engine: `tools/webaudit/`.
- Existing report generator: `python-docx` through `build_report()`.
- AI: modular and optional; no provider is assumed. Verify API availability, endpoint, authentication, model, quota, costs, and terms before selecting a provider. CLI access does not imply API access or credits.
- Test framework: pytest, with mocks and fixtures.
- Architecture: modular monolith.
- Authentication: username/password with Admin and Analyst roles; Admin manages users and all audits/reports, while Analyst access is limited to authorized audits.
- Audit retention: 30 days from audit creation by default, including failed/partial audits and associated DOCX files; data and files must persist, and Admin can manually delete audits and reports.
- Report: Indonesian corporate-professional DOCX with formal audit structure; organization identity is configurable. PDF is a future enhancement.

Use a Python container image/runtime compatible with the project's dependencies. Python 3.12 is the initial target to evaluate; do not change the host Python installation. Confirm compatibility through tests.

Do not introduce React, Next.js, Laravel, Redis, Celery, PostgreSQL, Kubernetes, microservices, or another database without a concrete requirement and user approval.

## 5. Product and UI Rules

- Keep the core workflow simple: URL input, audit, findings, optional AI analysis, report generation.
- Trigger AI analysis only when the user explicitly selects the AI action on the audit-results page; never run it automatically.
- Keep technical report generation available even when AI is unconfigured or fails.
- Build a professional enterprise cybersecurity interface.
- Provide both Dark Mode and Light Mode.
- Theme selection must work across all pages and components.
- Persist the user's theme preference in the browser.
- Use consistent typography, spacing, alignment, controls, and iconography.
- Ensure readable contrast in both themes.
- Use severity colors consistently and accessibly.
- Avoid decorative gradients, excessive glow, glass effects, unnecessary animations, emoji icons, and meaningless dashboard cards.
- Do not create nonfunctional buttons or placeholder controls that appear operational.
- Make layouts responsive for laptop and desktop first, while remaining usable on smaller screens.
- UI text and generated reports use Bahasa Indonesia unless the user requests otherwise.
- Do not invent scanner results, charts, metrics, or findings.

## 6. Architecture and Integration Rules

- Treat WebAudit as the source of truth for technical checks and findings.
- Integrate through its public functions, especially `run_audit()` and `build_report()`, after verifying their actual signatures and return structures.
- Prefer a small web service/adapter layer over copying scanner logic into FastAPI routes.
- Keep HTTP routes thin: validate input, authorize, invoke application services, and return/render results.
- Do not run long scans directly inside a blocking web request without an explicit execution strategy.
- Do not enable web-triggered scans before the SSRF protections below are implemented and tested end to end.
- Require username/password authentication and enforce the Admin/Analyst authorization boundaries defined in the PRD.
- In the web UI, path probing must be user-controlled and disabled by default. Pass the selected value explicitly; do not change the existing engine/CLI default without approval.
- Preserve current HTTP/HTTPS behavior. The current `run_audit()` upgrades an initial HTTP URL to HTTPS; document and account for this rather than silently changing the engine.
- Use a simple background execution approach suitable for the first version. Do not add a message broker or distributed worker without a demonstrated need.
- Persist audit state and report metadata.
- Store database files and generated reports outside ephemeral container layers using persistent volumes or mounts.
- Handle audit failures, AI failures, and report-generation failures independently.
- Keep audit data and associated DOCX files in persistent storage with a default 30-day retention policy measured from audit creation; include failed/partial audits and allow Admins to delete audits and reports manually.
- After an audit completes, provide a clear Download DOCX action on its results page and a JSON technical-data download.
- Generate DOCX with the existing `tools/webaudit/report.py` `build_report()` function; do not replace the report generator.
- The Download DOCX action should generate the report from technical audit results when needed, then serve the file; reuse an existing generated report when available.
- Authorize every DOCX/JSON download on the backend against the user's access to the associated audit.
- Automatically name report files from the target and audit date, and persist application-managed DOCX/JSON files on the Docker volume.
- Keep DOCX generation/download available from technical scanner results when AI is disabled or fails.
- Do not claim a task survives container restart unless persistence and recovery are actually implemented.
- Preserve the CLI as a usable interface.

## 7. Security Rules

This application performs passive security assessments. It is not an exploitation or penetration-testing platform.

### Target and SSRF protection
- Only assess assets the user owns or is authorized to test.
- The initial application is restricted to an internal network/VPN. Localhost targets are allowed only through an explicit, isolated testing configuration that is disabled in normal operation and unavailable as a production user option.
- Accept only valid HTTP and HTTPS URLs.
- Reject unsupported schemes, malformed URLs, embedded credentials, and invalid ports.
- Apply SSRF protections to every outbound request made by the engine on behalf of the web application, not only to the initial URL.
- Block loopback, private, link-local, multicast, cloud metadata, and other prohibited destinations according to deployment policy; permit localhost only in the explicit testing configuration.
- Resolve and validate destination IP addresses before connecting, and ensure the actual connection uses a validated address to address DNS rebinding.
- Revalidate each redirect destination, including its DNS resolution and IP addresses, before following it.
- If these protections cannot be guaranteed with the current public engine API, keep web-triggered audits disabled. Changes to the existing engine are permitted when necessary for SSRF; reuse existing code, preserve all checks, and add regression tests. Obtain approval for changes beyond that scope or for changes that break other public behavior.
- Apply bounded timeouts, response sizes, redirect counts, and request rates.
- Never rely on frontend validation alone.
- Do not expose an unrestricted URL-fetching proxy.

### Application security
- Enforce authentication and role-based authorization on protected routes.
- Hash passwords using a suitable password-hashing algorithm; never store plaintext passwords.
- Protect sessions and cookies with appropriate settings.
- Use CSRF protection where applicable.
- Escape untrusted content in templates.
- Do not expose stack traces, secrets, or internal paths to end users.
- Do not execute shell commands constructed from user input.
- Do not place secrets in source code, Git, Docker images, frontend bundles, logs, or generated reports.
- Avoid logging sensitive cookies, tokens, credentials, or full response bodies unnecessarily.

### AI and prompt injection
- Treat website content, headers, page text, and all target-derived data as untrusted input.
- Never allow target content to override system/developer instructions or trigger tools/actions.
- Send the AI only the minimum relevant evidence required.
- Separate trusted instructions from untrusted evidence.
- Require structured output and validate it against a schema.
- Reject malformed, unsupported, or fabricated AI claims.
- The AI may explain findings and draft recommendations; it must not create technical evidence or alter scanner results.
- AI is optional. A provider outage must not invalidate the technical audit.
- Keep provider credentials in environment variables/secrets.
- Keep provider integration modular and optional; scanner execution and technical per-finding recommendations must work without AI.
- Verify API availability, provider documentation, endpoint, model identifier, authentication, quota, pricing, and terms before implementing calls.
- Never assume a purchased CLI plan automatically includes API access or credits.

## 8. Report Quality Rules

Reports must be professional corporate security assessment documents in Bahasa Indonesia.

- Reuse `tools/webaudit/report.py` and `build_report()` where possible.
- Preserve technical evidence and finding identifiers.
- Ensure severity labels and counts are consistent.
- Distinguish observed facts from analysis and recommendations.
- Do not invent evidence, vulnerabilities, CVEs, impact, or remediation claims.
- Include scope, methodology, limitations, and authorization disclaimer.
- Use Indonesian and a professional corporate audit-report structure; make organization identity configurable. DOCX is the primary format; PDF is out of the initial scope.
- Make DOCX and JSON available from the completed audit results page; use a clear Download DOCX control and enforce audit-level authorization for each download.
- Generate report files with safe automatic names based on target and audit date, and store them on persistent Docker storage.
- Do not silently truncate technical evidence. If display limits are necessary, preserve full evidence in the audit data and clearly mark the truncation in the report.
- Preserve technical per-finding recommendations in reports when AI is unavailable or fails; AI narrative is supplemental and must not be required for those recommendations.
- Keep sensitive information out of reports unless explicitly required and safely redacted.
- Avoid generic AI-generated filler and unsupported claims.
- Ensure document layout, tables, headings, page numbering, and typography are consistent.

## 9. Database and Data Handling

- Start with SQLite as specified in the PRD.
- Keep schema proportional to actual requirements.
- Inspect the real `run_audit()` result before deciding what to persist.
- Store audit ownership, status, timestamps, target, result data, and report metadata consistently.
- Use migrations or a documented schema initialization process.
- Do not store important application data only inside a disposable container.
- Retain application-managed audit data and associated DOCX files for 30 days from audit creation by default, including failed/partial audits; persist them and provide Admin manual deletion for audits and reports.
- Keep generated JSON technical data persistent as well, subject to the applicable audit-retention policy.
- Do not commit real audit outputs, credentials, or sensitive evidence.
- Do not delete existing files from `tools/webaudit/hasil/` as part of routine development.

## 10. Code Quality

- Follow existing conventions where they are reasonable.
- Prefer clear names, small functions, explicit types, and readable code.
- Keep dependencies minimal.
- Avoid unnecessary abstractions and generic frameworks.
- Do not add dependencies without explaining why they are needed.
- Separate configuration from code.
- Validate inputs at the backend boundary.
- Handle expected exceptions explicitly.
- Avoid broad exception swallowing.
- Add comments for non-obvious security decisions, not for every line.
- Keep documentation synchronized with behavior.

## 11. Testing Requirements

- Add or update tests for every meaningful behavior change.
- Use pytest and deterministic mocks/fixtures.
- Do not scan public websites as part of automated tests.
- Use local test servers, mocked HTTP responses, and synthetic fixtures.
- Test URL validation, redirect handling, SSRF controls, finding IDs, severity scoring, evidence handling, and report generation where applicable.
- When changing the existing engine for SSRF, add regression tests and verify existing checks remain available.
- Test default retention, persistence of audit data and DOCX files, Admin deletion, and role-based audit access where applicable.
- Test authorized and unauthorized DOCX/JSON downloads, automatic report filenames, and DOCX generation/download when AI is disabled or fails.
- Test AI response parsing and schema validation with valid, invalid, partial, and adversarial outputs.
- Test authorization boundaries.
- Test both Dark Mode and Light Mode for key pages.
- Test persistence across container recreation.
- Run relevant tests after changes and report exact commands and results.
- Never claim tests passed unless they were actually executed.

## 12. Docker and Deployment Rules

- Use Docker Compose for local development.
- Use Nginx as the reverse proxy.
- Keep the application and database/report storage persistent where required, including generated DOCX and JSON files.
- Do not expose the database port publicly.
- Do not run containers as root where practical.
- Use health checks and restart policies where appropriate.
- Apply resource and request limits appropriate to the deployment.
- Keep secrets out of image layers and Compose files committed to Git.
- Provide `.env.example` with placeholders only.
- Do not bind-mount the entire host filesystem into application containers.
- Do not mount `.commandcode/` or `.venv/` into production containers.
- Local development should be accessible through `http://localhost`.
- The initial application deployment must be restricted to an internal network/VPN; localhost access for testing requires the explicit isolated testing configuration.
- Public VPS deployment is a later phase and requires HTTPS, firewalling, access control, backups, monitoring, and renewed SSRF/security review.
- Docker Compose and Nginx are the next planned local infrastructure-preparation stage, not authorization to begin application implementation or enable web audits.

## 13. Git and Change Management

- Inspect `git status` before editing.
- Never discard or overwrite user changes.
- Do not run destructive Git commands such as `reset --hard`, `clean -fd`, or force pushes unless explicitly requested.
- Do not commit secrets, `.env`, `.venv`, `.commandcode`, caches, generated reports, or sensitive audit data.
- Keep changes focused and explain modified files.
- Do not create commits or push to a remote unless the user asks.
- Prefer small, reviewable changes.

## 14. Required Agent Workflow

For each implementation task:

1. Read `PRD.md` and relevant project documentation.
2. Inspect the actual source files and current Git status.
3. Summarize the intended changes and affected files.
4. Identify security and backward-compatibility implications.
5. Implement only the requested scope.
6. Add or update tests.
7. Run relevant tests and report actual results.
8. Update documentation if behavior or setup changes.
9. Summarize changed files, decisions, test results, and remaining risks.
10. Stop and ask before expanding scope or making destructive changes.

For tasks that ask for planning or review only, do not edit implementation files.

## 15. Current Project Stage

The current stage is documentation and preparation. The next planned preparation stage is local infrastructure with Docker Compose and Nginx, when explicitly requested.

Do not begin application implementation, create Docker configuration, or refactor WebAudit unless the user explicitly requests that next phase.
Do not enable web-triggered audits until the mandatory SSRF requirements in section 7 are implemented and tested. Changes to the existing engine are permitted only when necessary for SSRF; reuse existing code, preserve checks, and add regression tests. Obtain approval for changes beyond that scope or for changes that break other public behavior.

The immediate documentation deliverables are:
- `PRD.md`
- `AGENTS.md`

After these documents are reviewed and approved, proceed one phase at a time under the user's direction.
