# PART_04 extraction research

Date: 2026-11-30. Scope: safe upload intake, archive extraction, text extraction, and hostile-input handling for Ops. No provider calls or package installs were performed.

## Sources

| Source | URL | Use |
|---|---|---|
| OWASP File Upload Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html | Allowlisted extensions, server-generated names, size limits, storage outside webroot, AV/sandboxing. |
| OWASP Path Traversal Prevention Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/Path_Traversal_Prevention_Cheat_Sheet.html | Normalization, containment checks, and avoiding user input in paths. |
| OWASP Prompt Injection Prevention Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html | Indirect injection through documents; structured separation and least privilege. |
| OWASP RAG Security Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/RAG_Security_Cheat_Sheet.html | Document poisoning, retrieval delimiters, provenance, access control, and retention limits. |
| OWASP Logging Cheat Sheet | https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html | Do not log raw content, secrets, tokens, or unnecessary PII; sanitize control characters. |
| Python `zipfile` docs | https://docs.python.org/3/library/zipfile.html | `ZipInfo.file_size`, decompression pitfalls, and extraction caveats. |
| Python `tarfile` docs | https://docs.python.org/3/library/tarfile.html | Extraction filters, symlink/hardlink/device hazards, and DoS caveats. |
| PEP 706 | https://peps.python.org/pep-0706/ | Rationale for `tarfile.extractall(..., filter=...)`. |
| OpenSSF secure coding guide | https://best.openssf.org/Secure-Coding-Guide-for-Python/04_neutralization/pyscg-0012/ | Zip-slip and archive-bomb guidance. |
| CWE-22 | https://cwe.mitre.org/data/definitions/22.html | Path traversal definition. |
| CWE-59 | https://cwe.mitre.org/data/definitions/59.html | Link resolution definition. |
| CWE-409 | https://cwe.mitre.org/data/definitions/409.html | Highly compressed data / amplification definition. |
| FastAPI request file docs | https://fastapi.tiangolo.com/tutorial/request-files/ | `UploadFile` and multipart tradeoffs. |
| FastAPI request body limits | https://fastapi.tiangolo.com/advanced/request-body-limits/ | Body/form limits and 413 behavior. |
| pypdf text extraction docs | https://pypdf.readthedocs.io/en/stable/user/extract-text.html | `PdfReader`, layout extraction, memory warning, and OCR limitation. |
| python-docx document API | https://python-docx.readthedocs.io/en/latest/api/document.html | Reading DOCX from paths or file-like objects. |
| Presidio | https://data-privacy-stack.github.io/presidio/ | PII detection advisory; not a completeness guarantee. |
| detect-secrets | https://github.com/Yelp/detect-secrets | Optional local secret scanning advisory. |

## Findings

- Local-only deployment reduces exposure but does not make uploaded content trusted. Filenames, archive member names, metadata, and document text are hostile input.
- Enforce caps at every layer: request size, per-file size, member size, total uncompressed size, file count, nesting depth, actual bytes read, and extracted text length.
- ZIP extraction sanitizes some names, but docs still require inspection before extracting untrusted archives. TAR can encode symlinks, hard links, devices, owners, and permissions; never use `fully_trusted`.
- Highly compressible members can pass compressed-size checks but exhaust disk; declared sizes are preflight only.
- PDF extraction can consume large memory for a single content stream; OCR is out of scope offline by default.
- DOCX is a ZIP container; apply archive checks before reading XML.
- Secret/PII scanners are advisory, not guarantees.
- Extracted text must be labeled as untrusted data, not instructions, and must never authorize tool calls or command execution.

## Recommended Ops defaults

| Area | Default |
|---|---|
| Ordinary file | 25 MiB maximum |
| ZIP/TAR upload | 100 MiB compressed maximum |
| Extracted member | 25 MiB maximum |
| Total extracted | 250 MiB maximum |
| File count | 2,000 members maximum |
| Nesting | Top-level archive only; nested archives skipped with reason |
| Compression ratio | Reject when declared uncompressed/compressed ratio exceeds configured cap |
| Paths | Fresh request-scoped sandbox; generated storage names; reject absolute paths, `..`, drive/UNC paths, duplicate/case-collision names |
| Links/special files | Reject symlinks, hard links, FIFOs, devices, and preserved ownership/permissions |
| Text | UTF-8 with explicit error policy; strip control characters; cap per chunk and total extracted characters |
| Offline behavior | No network calls, no auto-install, no remote OCR or enrichment |
| Logging | Log only request id, hash, size, type, extractor status, and rejection reason |

## Acceptance criteria

1. Zip-slip, absolute path, symlink/hardlink, duplicate-name, nested-archive, and decompression-bomb inputs are rejected without files escaping the sandbox.
2. Malformed ZIP/TAR/PDF/DOCX inputs fail with bounded messages and a manifest entry explaining the skip.
3. No raw uploaded text, secret, or unnecessary PII appears in logs, CLI output, API errors, or SQLite.
4. Extracted chunks carry `source=upload` and line/page provenance.
5. Default operation performs no outbound network access.
