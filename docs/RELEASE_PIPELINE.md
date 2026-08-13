# Release pipeline contract

## Canonical release source

Formal release source is addressed by a full 40-character commit SHA and materialized directly
from that commit's Git tree and blob objects. `scripts/canonical_git_source.py` enumerates the tree
with NUL-delimited `git ls-tree -r -z --full-tree` output and reads every supported blob with
`git cat-file blob`. These plumbing commands return object database bytes; no checkout, EOL,
clean/smudge, or Git LFS transformation is applied.

Only regular tracked files (`100644` and `100755`) are currently supported. Symbolic links,
gitlinks, unknown modes, LFS pointers, unsafe paths, missing objects, non-empty output roots, and
post-materialization file-set/hash differences fail closed. The generated
`canonical-source-manifest.json` records commit, path, mode, blob OID, size, and SHA-256 and is
kept outside the build source tree.

The formal policy additionally requires the requested commit to equal `HEAD` and the tracked
working tree to be clean. Working-tree bytes may be recorded for diagnostics, but they are never
release authority. Build with:

```powershell
python scripts/build.py --source-commit <full-40-character-commit>
```

Formal verification builds only the Wheel (`python -m build --wheel`). It rejects source
distributions or other archive side effects in its private output directory.

ResearchTrace Windows release tooling uses one explicit `release-identity.json` as the
authoritative link between a source commit and the formal Wheel. No release script contains a
trusted Wheel hash.

## Produce the identity

After the formal Wheel is built from the validated canonical Git-blob source, produce its identity
with:

```powershell
python packaging/windows/release_identity.py `
  --wheel <formal-wheel> `
  --pyproject pyproject.toml `
  --source-commit <full-40-character-commit> `
  --output <release-identity.json>
```

The manifest records schema version, source commit, canonical project name, project version,
Wheel filename, byte size, and SHA-256. Its output path is an explicit generated release output;
it must not be placed in tracked source or historical evidence.

## Consume the identity

The Windows distribution entry point requires all release-specific paths and identity values:

```powershell
packaging/windows/build_windows_distribution.ps1 `
  -ExternalWorkRoot <outside-checkout-work-root> `
  -ReleaseIdentityPath <release-identity.json> `
  -EvidenceRoot <new-release-evidence-root> `
  -SourceCommit <full-40-character-commit>
```

Runtime assembly, installer audit, and audit handoff receive the same identity path, Wheel path,
and expected source commit. Each Python consumer reloads the manifest and independently verifies:

- the exact schema and ResearchTrace project name;
- source commit equality;
- project name and version against `pyproject.toml`;
- actual Wheel filename and size;
- actual Wheel SHA-256;
- actual Wheel `METADATA` name and version.

Any missing, malformed, or mismatched input fails closed. There is no skip or trust-any-Wheel
mode.

## Evidence and generated outputs

Every new release invocation must provide a distinct `EvidenceRoot`. Build and audit writers
reject the project root, Git metadata, tracked source directories, and the historical
`.test-results/freeze` tree. Generated runtime and installer-input manifests are written only to
the runtime output or the supplied evidence root; the historical tracked
`packaging/windows/installer-file-manifest.json` is not overwritten.

The audit handoff verifier is read-only. It may explicitly read historical freeze evidence for
backward audit compatibility, but it does not write to that tree.

## Archive policy

Release verification does not create export, audit, or handoff archives. Archive creation is a
separate user-controlled operation and is not required by this pipeline.
