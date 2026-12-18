# Document Worker – Implementation Handoff

**Version:** 1.0  
**Status:** Ready for implementation  
**Target environment:** Ubuntu Server 24.04 LTS  
**Implementation language:** Python  
**Deployment:** Docker Compose

## 1. Project Objective

Implement a reusable Document Worker that provides document collection and storage capabilities to external AI assistants through a remote MCP interface.

The initial use case is collecting financial reports from public websites and organizing them in Google Drive.

The Worker must operate as a deterministic execution service rather than an autonomous AI assistant. It must not require an LLM, GPU, or AI provider subscription.

## 2. Scope

### 2.1 In Scope

- Remote MCP server using Streamable HTTP.
- Download PDF documents from approved public websites.
- Validate downloaded documents.
- Calculate SHA-256 checksums.
- Detect duplicate documents.
- Upload documents to Google Drive.
- Support single-document and batch imports.
- Persistent task execution and task status tracking.
- Retry failed operations.
- Google Drive OAuth 2.0 authentication.
- Structured logging and audit trails.
- Docker Compose deployment.
- HTTPS termination and client authentication.
- Health and readiness endpoints.

### 2.2 Out of Scope

- LLM execution.
- Autonomous web browsing.
- Website crawling.
- Arbitrary shell execution.
- Financial report analysis.
- OCR.
- Financial table extraction.
- Vector databases.
- RAG pipelines.
- Automated trading.
- Redis, RabbitMQ, PostgreSQL and Kubernetes.

## 3. Architecture

```text
External AI Assistant
        |
        | HTTPS / MCP
        v
Reverse Proxy
        |
        v
MCP Server
        |
Application Services
        |
        +-- Task Manager
        +-- Document Import Service
        +-- Document Validator
        +-- Duplicate Detection
        |
Infrastructure Adapters
        |
        +-- HTTP Downloader
        +-- Google Drive Adapter
        +-- SQLite Repository
        +-- Temporary File Storage
```

The MCP layer must expose application capabilities without implementing business logic directly.

The application layer must orchestrate document processing.

Infrastructure adapters must encapsulate external dependencies.

## 4. Technology Stack

| Component      | Technology                        |
| -------------- | --------------------------------- |
| Language       | Python 3.12+                      |
| MCP            | Official MCP Python SDK / FastMCP |
| Transport      | Streamable HTTP                   |
| HTTP Client    | HTTPX                             |
| Validation     | Pydantic                          |
| PDF Validation | PyMuPDF                           |
| Database       | SQLite with WAL mode              |
| Google Drive   | Google Drive API v3               |
| Authentication | OAuth 2.0                         |
| Reverse Proxy  | Nginx                             |
| Deployment     | Docker Compose                    |
| Testing        | Pytest                            |
| Logging        | Structured JSON                   |

Use stable, mutually compatible dependency versions. Pin dependencies using a lock file.

## 5. Architectural Rules

1. MCP handlers must not directly access the database or filesystem.
2. Business logic must not depend on MCP transport.
3. External services must be accessed through explicit interfaces.
4. Every external operation must have a timeout.
5. Every task must have a unique identifier.
6. Document imports must be idempotent.
7. Credentials must never appear in logs or task results.
8. Failed operations must be recoverable.
9. Blocking PDF or Google API operations must not block the asynchronous event loop.
10. The service must support graceful shutdown.

## 6. Domain Models

### DocumentImportRequest

```json
{
  "source_url": "https://example.com/report.pdf",
  "filename": "VND_2025_FY_Annual_Report.pdf",
  "destination": "vnd_annual_reports",
  "metadata": {
    "ticker": "VND",
    "year": 2025,
    "period": "FY",
    "document_type": "annual_report"
  },
  "idempotency_key": "optional-client-generated-key"
}
```

Destination must be a configured alias.

Clients must not be allowed to specify arbitrary filesystem paths or unrestricted Google Drive folder IDs.

### Document

```text
id
source_url
filename
mime_type
size_bytes
sha256
destination
drive_file_id
drive_file_url
metadata
created_at
updated_at
```

### Task

```text
id
type
status
request
result
error_code
error_message
attempt_count
max_attempts
created_at
started_at
completed_at
next_retry_at
```

### TaskItem

```text
id
task_id
document_id
status
processing_stage
attempt_count
error_code
error_message
created_at
updated_at
```

Batch tasks must track each document independently.

## 7. Task State Machine

```text
QUEUED
   |
RUNNING
   |
   +-- SUCCEEDED
   |
   +-- PARTIALLY_SUCCEEDED
   |
   +-- RETRY_WAIT --> QUEUED
   |
   +-- FAILED
   |
   +-- CANCELLED
```

Rules:

- A task becomes RUNNING only after a worker claims it.
- Task claiming must be atomic.
- A task must not be processed simultaneously by multiple workers.
- A retry must preserve successful items.
- Interrupted tasks must be recovered after service restart.
- Cancellation must be cooperative.
- Completed remote uploads must not be silently deleted when a task is cancelled.

## 8. MCP Tool Contracts

### worker_health

Return service version, readiness and enabled capabilities.

Do not expose secrets, internal addresses or sensitive infrastructure details.

### list_destinations

Return configured storage destination aliases.

### import_document

Accept a DocumentImportRequest and return a task ID immediately.

### import_documents

Accept a bounded collection of DocumentImportRequest objects and return a batch task ID.

### get_task_status

Accept a task ID and return task status and aggregate progress.

### get_task_result

Return per-document results, Drive references and sanitized errors.

### retry_task

Retry eligible failed items without re-uploading successful documents.

### cancel_task

Request cooperative cancellation.

### list_documents

Return paginated document metadata with optional filters:

- ticker
- year
- period
- document_type
- destination

### get_document_metadata

Return metadata for a specific registered document.

## 9. Document Import Workflow

```text
Validate request
    |
Validate source URL
    |
Resolve configured destination
    |
Check idempotency record
    |
Download into temporary storage
    |
Validate PDF
    |
Calculate SHA-256
    |
Check existing document
    |
Upload to Google Drive
    |
Verify uploaded file
    |
Persist metadata
    |
Remove temporary file
    |
Return result
```

The task must not report success before the Drive upload and metadata verification have completed.

## 10. Downloader Requirements

The Downloader must:

- Use HTTPS by default.
- Accept only explicitly approved source domains.
- Validate every redirect.
- Enforce connection and read timeouts.
- Enforce a maximum response size.
- Stream responses to temporary storage.
- Reject unsupported protocols.
- Reject invalid or malformed URLs.
- Validate the actual downloaded content.
- Clean up incomplete downloads.
- Support bounded retries for transient failures.

DNS resolution and outbound connection handling must prevent access to private, loopback, link-local and reserved network destinations.

Network-level egress restrictions must supplement application-level URL validation.

Suggested defaults:

```text
Connection timeout: 10 seconds
Read timeout: 60 seconds
Maximum file size: 100 MB
Maximum redirects: 3
Maximum concurrent downloads: 4
Maximum batch size: 50
Maximum retry attempts: 3
```

## 11. Document Validation

The MVP supports PDF documents only.

Validation must include:

- File signature verification.
- Actual file type detection.
- Non-zero file size.
- Configured size limit.
- Ability to open the PDF with the selected parser.
- Page count extraction.
- SHA-256 calculation.

Do not trust file extensions or HTTP Content-Type alone.

Encrypted, corrupted or unsupported PDFs must return explicit validation errors.

PDF processing must be isolated with appropriate resource limits.

Embedded scripts, links and instructions within documents must never be executed.

## 12. Deduplication and Idempotency

Use two distinct mechanisms:

### Request Idempotency

Repeated requests with the same idempotency key must return the existing task when the request payload matches.

Conflicting payloads using the same key must be rejected.

### Content Deduplication

Use SHA-256 and destination identity to identify previously imported documents.

A duplicate import must return the existing verified Drive reference.

Deduplication must not prevent storing the same document in different explicitly authorized destinations.

The system must recover safely from an upload succeeding before the local database transaction completes.

Store a stable import identifier in Google Drive application properties where supported.

## 13. Google Drive Integration

Use Google Drive API v3.

The adapter must support:

- Credential refresh.
- Destination folder validation.
- File lookup.
- Duplicate reconciliation.
- Resumable uploads where appropriate.
- Uploaded file metadata retrieval.
- File size verification.
- Checksum verification when supported.

The Worker must not expose general-purpose Drive deletion, sharing or permission-modification tools.

### Authentication

Use OAuth 2.0 with offline access and refresh tokens for personal Google Drive.

Credential enrollment must be performed separately by an authorized administrator.

Do not implement password-based Google authentication.

Use the least privileged OAuth scopes compatible with the required destination access.

### Authorization Boundaries

Maintain an explicit destination registry.

Example:

```yaml
destinations:
  vnd_financial_statements:
    provider: google_drive
    folder_id: 1m4IrPHmZBemEIHHSetzmzoOF-M7Fi7cM

  vnd_annual_reports:
    provider: google_drive
    folder_id: 1l0dO3eAC82l4_38zgZBvzrPeP2wZQF0Y

  vnd_corporate_governance:
    provider: google_drive
    folder_id: 1bGEDwWg9XMTV5uWx3566e-ljCFmIe-i4

  vnd_shareholder_meetings:
    provider: google_drive
    folder_id: 130s8EtBLN16Wdyswl1UeizSKAIFP-btF

  vnd_industry_data:
    provider: google_drive
    folder_id: 1ACWfm6KvUF2kAU3Ke5PJQtvT1I-3Sx6O

  vnd_market_data:
    provider: google_drive
    folder_id: 1-qkMjw-UbuCXSAb0kypxBMz8rZ25QBMa

  vnd_research:
    provider: google_drive
    folder_id: 1H97zP6n-EynEyNcNoVUfsacUr-ovp6jG

  vnd_monitoring:
    provider: google_drive
    folder_id: 1HeQhUuVomOURdPQ3wZI0FUyni74ZsCq5
```

These folder IDs are the existing VND research directories.

The administrator must verify destination access during deployment.

## 14. Configuration

Configuration must be externalized.

```yaml
server:
  host: 0.0.0.0
  port: 8000
  mcp_path: /mcp

storage:
  database_path: /data/worker.db
  temporary_directory: /data/tmp
  temporary_retention_hours: 24

worker:
  concurrency: 4
  max_batch_size: 50
  max_attempts: 3
  shutdown_timeout_seconds: 30

downloader:
  max_file_size_mb: 100
  connect_timeout_seconds: 10
  read_timeout_seconds: 60
  max_redirects: 3
  allowed_hosts:
    - www.vndirect.com.vn
    - vndirect.com.vn

google_drive:
  credentials_path: /run/secrets/google_credentials
  token_path: /run/secrets/google_token
```

Additional source domains must be explicitly configured by an administrator after verification.

Secrets must be stored outside version-controlled configuration.

## 15. Error Contract

Return consistent machine-readable errors.

```json
{
  "error": {
    "code": "DOWNLOAD_TIMEOUT",
    "message": "Document download exceeded the configured timeout.",
    "retryable": true
  }
}
```

Required error codes:

```text
INVALID_REQUEST
INVALID_SOURCE_URL
SOURCE_NOT_ALLOWED
DESTINATION_NOT_ALLOWED
DOWNLOAD_TIMEOUT
DOWNLOAD_FAILED
FILE_TOO_LARGE
INVALID_PDF
ENCRYPTED_PDF
DUPLICATE_DOCUMENT
IDEMPOTENCY_CONFLICT
DRIVE_AUTH_FAILED
DRIVE_PERMISSION_DENIED
DRIVE_RATE_LIMITED
DRIVE_UPLOAD_FAILED
UPLOAD_VERIFICATION_FAILED
TASK_NOT_FOUND
TASK_CANCELLED
INTERNAL_ERROR
```

Do not return stack traces, access tokens or raw credential information to clients.

## 16. Retry Policy

Retry only transient failures.

Examples:

- Network interruption.
- Connection timeout.
- External rate limiting.
- Temporary upstream server failure.

Do not automatically retry:

- Invalid URL.
- Unauthorized destination.
- Invalid PDF.
- Permanent permission failure.
- Invalid authentication requiring administrator action.

Use exponential backoff with jitter and honor applicable upstream Retry-After headers.

Persist retry scheduling in SQLite.

## 17. Database Requirements

SQLite is sufficient for the MVP.

Required tables:

```text
tasks
task_items
documents
idempotency_keys
schema_migrations
audit_events
```

Requirements:

- Enable WAL mode.
- Enable foreign keys.
- Apply database migrations at startup.
- Use parameterized queries.
- Add unique constraints for idempotency and document identity.
- Maintain transactional consistency.
- Support database backup and restore.
- Store all timestamps in UTC.

Run a single Worker service instance for the initial deployment.

Horizontal scaling is outside MVP scope.

## 18. Security Requirements

### Network

- Require HTTPS for remote access.
- Bind internal service ports to a private Docker network.
- Do not expose SQLite or local file storage.
- Restrict outbound access.
- Configure request rate limits.
- Enforce request body size limits.

### MCP Authentication

- Require authenticated access to all document and task tools.
- Use an authentication mechanism compatible with the intended MCP client.
- Do not assume arbitrary custom API keys are supported by ChatGPT.
- Validate token audience, expiration and authorization.
- Apply per-client destination permissions.
- Validate Origin and Host headers as required by the transport.

### File Security

- Sanitize filenames.
- Prevent directory traversal.
- Use randomly generated temporary filenames.
- Reject unsupported file types.
- Never execute downloaded documents.
- Run PDF processing with resource limits.

### Container Security

- Run as a non-root user.
- Drop unnecessary Linux capabilities.
- Do not mount the Docker socket.
- Do not use privileged containers.
- Prefer a read-only root filesystem.
- Mount writable storage only where required.
- Apply CPU and memory limits.

### Credential Security

- Never commit OAuth credentials or refresh tokens.
- Never expose secrets through MCP tools.
- Restrict credential file permissions.
- Support credential revocation and rotation.

## 19. Observability

Provide structured JSON logs.

Recommended fields:

```text
timestamp
level
service
event
task_id
document_id
client_id
processing_stage
duration_ms
status
error_code
```

Never log authorization headers or sensitive URL query parameters.

Expose internal health endpoints:

```text
GET /healthz
GET /readyz
```

Track:

- Task completion count.
- Failed task count.
- Retry count.
- Queue depth.
- Download duration.
- Upload duration.
- Bytes downloaded.
- Bytes uploaded.
- Duplicate document count.
- Google Drive API errors.

Prometheus integration is optional for MVP but instrumentation boundaries should allow future integration.

## 20. Deployment

Target Ubuntu Server:

```text
CPU: 4 vCPU
RAM: 4 GB
Storage: 50 GB SSD
GPU: Not required
```

Docker Compose services:

```text
nginx
document-worker
```

Persistent volumes:

```text
worker-data
worker-credentials
```

Deployment deliverables:

- Dockerfile.
- compose.yaml.
- Nginx configuration.
- Example application configuration.
- Example environment configuration.
- OAuth enrollment utility.
- Database migrations.
- Startup and health checks.
- Backup and restore instructions.
- Administrator deployment guide.

The reverse proxy must support MCP Streamable HTTP correctly, including applicable streaming responses and session headers.

## 21. Testing Requirements

### Unit Tests

- Source URL validation.
- Destination authorization.
- Filename sanitization.
- Checksum calculation.
- Document validation.
- Retry classification.
- Task state transitions.
- Idempotency.
- Duplicate detection.

### Integration Tests

- Download from a controlled HTTP test server.
- Process valid and invalid PDF fixtures.
- Upload through a mocked Drive adapter.
- Recover interrupted tasks.
- Retry partial batch failures.
- Reject unauthorized destinations.
- Verify duplicate reconciliation.

### End-to-End Tests

Use a dedicated test Drive folder.

Test:

1. Authenticate through the MCP interface.
2. Submit a valid document import.
3. Poll task status.
4. Confirm successful upload.
5. Verify returned Drive metadata.
6. Submit the same document again.
7. Confirm that duplicate files are not created.
8. Restart the Worker during task processing.
9. Verify recovery without duplicate uploads.

Tests must not modify production investment documents.

## 22. Implementation Milestones

### M0 – Connectivity Proof

Implement a minimal authenticated MCP server exposing worker_health.

Verify compatibility with the intended AI client before implementing the complete Worker.

Acceptance:

- Remote HTTPS connectivity works.
- Authentication works.
- Tool discovery works.
- The intended client successfully invokes worker_health.

### M1 – Core Downloader

Implement configuration, URL validation, bounded downloading, PDF validation and checksum calculation.

### M2 – Google Drive Adapter

Implement OAuth enrollment, token refresh, destination validation, uploads and metadata verification.

### M3 – Persistent Task Engine

Implement SQLite persistence, task execution, recovery, retries and cancellation.

### M4 – MCP Application Interface

Expose document import, batch import, task status and document metadata tools.

### M5 – Production Hardening

Implement authentication, authorization, network restrictions, resource limits, audit logging and deployment documentation.

### M6 – Acceptance Testing

Execute end-to-end tests and verify the complete document collection workflow.

## 23. Definition of Done

The MVP is complete only when:

- An authorized remote MCP client can submit document import tasks.
- PDF documents are downloaded from approved sources.
- Invalid files are rejected.
- Documents are uploaded into configured Google Drive folders.
- Uploaded files are verified.
- Repeated requests do not create unwanted duplicates.
- Batch tasks report individual document results.
- Failed operations can be retried safely.
- Tasks survive service restarts.
- Unauthorized clients cannot invoke protected tools.
- Unauthorized destinations cannot be accessed.
- Credentials are not exposed.
- Automated tests pass.
- Deployment and operational documentation are complete.

## 24. Coding Agent Instructions

Implement milestones sequentially.

Before starting:

- Verify current MCP SDK documentation.
- Verify the intended client's remote MCP authentication requirements.
- Verify Google Drive API authentication and upload requirements.
- Record architecture decisions.
- Identify incompatible or ambiguous requirements.

During implementation:

- Do not expand scope without approval.
- Do not introduce unnecessary infrastructure.
- Prefer simple and maintainable components.
- Write automated tests alongside implementation.
- Do not hardcode credentials.
- Do not modify existing production documents.
- Stop and report critical security or compatibility blockers.

At the end of each milestone, provide:

```text
Implementation summary
Architecture decisions
Files changed
Tests executed
Test results
Known limitations
Security considerations
Remaining tasks
```

## 25. Future Extensions

The architecture should allow future implementation of:

- PDF text extraction.
- OCR.
- Financial table extraction.
- Document classification.
- PostgreSQL metadata storage.
- Financial data normalization.
- Scheduled document discovery.
- Object storage adapters.
- Integration with multiple AI orchestration platforms.

These capabilities must not be implemented as part of the initial MVP.
