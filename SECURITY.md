# Security Policy

## Reporting Vulnerabilities

If you discover a security vulnerability in ResearchTrace, please report it responsibly. Do not open a public issue. Instead, email the maintainers directly.

## Security Design

ResearchTrace is designed with a security-first approach:

### Data Locality

All data stays on your local machine by default. No data is transmitted to external servers. All data is stored in the `.researchtrace/` directory within your project.

### Secret Redaction

ResearchTrace automatically redacts common secret patterns from captured logs (stdout, stderr) and Git diffs before storage, including:

- API keys (OpenAI, Anthropic, Google, AWS, GitHub)
- Bearer tokens and access tokens
- Passwords and private keys
- Database connection strings with credentials
- Credential-bearing URLs

**Important limitations:**

- No automated redactor can guarantee perfect secret removal. ResearchTrace uses pattern matching which may miss novel or uncommon secret formats.
- Artifact file contents (images, CSV, JSON, text files, models) are stored verbatim with no secret scanning. If a research artifact contains embedded credentials, they will be stored as-is.
- Users should review captured data before sharing export bundles externally.

### Environment Capture

By default, ResearchTrace records only:
- Variable names (not values) for most environment variables
- Safe, non-secret values for a small allowlist (PATH, PYTHONPATH, etc.)
- Environment variables with names containing `SECRET`, `KEY`, `TOKEN`, `PASSWORD`, `CREDENTIAL`, or `AUTH` have their names excluded entirely

### File Safety

- Symlinks are not followed by default
- Files outside the project root are not copied
- `.env` files are not copied as artifacts, though their metadata (hash, size) may be recorded during filesystem snapshot
- SSH keys and credential directories (`.ssh/`, `.aws/`, etc.) are never accessed
- Path traversal is prevented
- Ignore patterns can be configured in `.researchtrace.toml`

### Process Safety

- User commands run with `shell=False` for argument injection prevention
- Signals are forwarded to child processes for graceful termination

## Supported Versions

| Version | Supported |
|---------|-----------|
| 0.1.x   | Yes |

## Security Tests

The test suite includes synthetic secret-redaction tests. No real credentials are ever placed in tests or examples.
