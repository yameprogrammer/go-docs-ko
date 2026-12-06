# Go Official Docs Korean Mirror

This repository is an unofficial, AI-assisted Korean translation mirror of the Go official documentation.

## Important notice

- The original Go documentation is maintained by the Go project and its contributors.
- This repository is not affiliated with, endorsed by, or officially maintained by the Go project.
- This project is intended as a community translation and reference mirror.
- For authoritative content, always check:
  - https://go.dev/doc
  - https://github.com/golang/go

## Goals

- Keep a Korean translation mirror synced with upstream Go documentation
- Use GitHub Actions to automate synchronization and translation
- Generate pull requests for human review before merge
- Publish a browsable static documentation site with MkDocs

## Documentation site

- GitHub Pages URL: https://yameprogrammer.github.io/go-docs-ko/
- Source docs directory: `docs/ko/`
- Static site tooling: MkDocs + Material theme
- Additional mirrored sections:
  - `docs/ko/go-dev-doc/` (go.dev/doc source mirror)
  - `docs/ko/pkg/std/` (std package summary pages)

## Local preview

From the repository root:

```bash
pip install -r scripts/requirements.txt
mkdocs serve
```

Then open:

- http://127.0.0.1:8000

You can run a strict local build check with:

```bash
mkdocs build --strict
```

## GitHub Pages deployment

- Workflow file: `.github/workflows/deploy-pages.yml`
- Trigger: push to `main` branch (and manual `workflow_dispatch`)
- Build command: `mkdocs build --strict`
- Deploy target: GitHub Pages artifact upload + `actions/deploy-pages`

## Content sync pipelines

- `scripts/translate_docs.py`: syncs and translates Markdown docs from `golang/go`.
- `scripts/sync_go_dev_doc.py`: syncs and translates Markdown docs from `golang/website` `_content/doc`.
- `scripts/generate_std_docs.py`: generates std package summary pages from `go list std`.
  - Optional flags:
    - `--translate-synopsis`: translate package synopsis to Korean.
    - `--include-go-doc-all`: include full API text from `go doc -all <pkg>`.

## Notes

This repository helps Korean readers access Go documentation more easily, but it is not an official Go documentation mirror. The source of truth remains the upstream Go documentation and source repositories.

## Incremental synchronization and failure handling

The scheduled workflow captures the upstream commit IDs once, then compares
them to the last successfully synchronized commits recorded in
`.upstream-go-sha` and `.upstream-website-sha`. Existing valid translations
of unchanged documents are reused byte-for-byte. New, changed, missing, or
clearly invalid translations are processed. Existing files not in the upstream
snapshot are retained for manual review rather than automatically deleted.

If a provider call fails or a translation fails the language sanity check, the
previous file is preserved (a missing file remains missing), the script exits
nonzero, and the workflow does not advance the upstream markers or publish an
updated PR. The next run retries against the same baseline. The standard
library generator reuses a previously translated synopsis if its English
synopsis has not changed; full API text is still regenerated as needed.

The language sanity check excludes Markdown code and URLs and catches obvious
English-only prose and known conversational boilerplate. It is not a substitute
for human review.

Run the offline regression tests (no translation API credentials required):

```bash
python -m unittest discover -s tests -v
```
