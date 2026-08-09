# Seventh Baseline — ResearchTrace

Date: 2026-07-15

## Environment

| Tool | Version | Available |
|------|---------|-----------|
| Python | 3.10.12 | Yes |
| uv | 0.11.19 | Yes |
| Node.js | v22.22.3 | Yes |
| npm | 10.9.8 | Yes |
| git | 2.34.1 | Yes |
| psutil | 7.2.2 | Yes |
| sqlalchemy | - | NO |
| typer | - | NO |
| rich | - | NO |
| fastapi | - | NO |
| pydantic | - | NO |
| pytest | - | NO |
| ruff | - | NO |
| mypy | - | NO |

## Network

DNS unreachable. PyPI proxy returns 403. No npm cache. No uv cache.

## Verification

| Command | Exit | Result |
|---------|-----:|--------|
| compileall | 0 | PASS |
| check_imports | 1 | 13/25 (12 blocked by missing deps) |

## Files

- Python src: 40
- Python tests: 21
- Web: 29
- Docs: 26

## Static assets

Only placeholder: `.gitkeep` + 161-byte `index.html` with "Frontend not built".

## Lock files

None: no `web/package-lock.json`, no `uv.lock`.

## Debris cleaned

23 `__pycache__` dirs, 70 `.pyc` files removed.

## Known defects from auditor

1. Doctor tests expect exit 0 but placeholder frontend causes exit 1
2. `rtrace init` does not create Project database row
3. SPA path traversal vulnerability
4. Metric dedup collapses conflicting values
5. Compare destroys metric series
6. Static contract script reports false positives
7. Sensitive dirs traversed before filtering (rglob)
