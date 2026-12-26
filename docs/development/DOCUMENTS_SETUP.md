# ScholarAI Document Management Setup

Model 09 implements secure, private, owner-scoped document storage.

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/documents` | List current student's documents |
| `POST /api/v1/documents` | Upload a new document |
| `GET /api/v1/documents/{id}` | Get document metadata |
| `POST /api/v1/documents/{id}/versions` | Add a new immutable version |
| `DELETE /api/v1/documents/{id}` | Soft-delete a document |
| `GET /api/v1/documents/{id}/download-url` | Issue a signed download URL |
| `GET /api/v1/documents/{id}/download` | Download with a signed token |

Upload, version, and delete require a student session and `X-CSRF-Token`.

## Validation

- Allowed MIME types: PDF, PNG, and JPEG.
- File content signatures are checked in addition to MIME type.
- Maximum file size is `OBJECT_STORAGE_MAX_BYTES` (20 MB by default).
- Storage keys are user-prefixed and safe.
- SHA-256 checksums are stored.
- File bytes are stored outside the database.

## Storage

Set `OBJECT_STORAGE_ROOT` to an absolute private directory. The local adapter
writes atomically and stores files below a user-specific folder. Production
object storage is a later deployment adapter; the interface is already
isolated.

## Versioning and lifecycle

- A document has one current version.
- New versions are append-only and numbered.
- Soft delete sets `deleted_at` and clears the current pointer.
- Status is derived from current version:
  `available`, `missing`, `pending_review`, or `expired`.
- Signed download URLs expire after five minutes.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_documents.py
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_config.py
cd apps/web
npm run typecheck
npm run lint
npm run test
```

Live PostgreSQL, real object storage, and malware scanning remain unavailable
in this environment. The current implementation validates file signatures and
stores private bytes locally; malware scanning and isolated extraction remain
later worker phases.
