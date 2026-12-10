# Linux Debug Assistant design

Linux Debug Assistant inspects a Linux host on demand. It gives operators a structured snapshot through a CLI or FastAPI and can use a language model to explain likely causes and suggest diagnostic checks. See the [README](README.md) for setup and usage.

## Architecture

```mermaid
flowchart LR
    Operator["Operator"] --> CLI["CLI<br/>cli.py"]
    Operator --> API["FastAPI<br/>main.py"]
    CLI --> Summary["Shared snapshot collector<br/>lda/summary.py"]
    API --> Summary
    Summary --> Metrics["CPU, memory, disk and processes<br/>psutil"]
    Summary --> Probes["Network and Docker probes"]
    Summary --> Journal["System journal and log triage"]
    Summary -->|"Snapshot for a debug request"| Analysis["Diagnosis<br/>lda/llm.py"]

    Runbooks["Markdown runbooks<br/>knowledge_base/"] --> Ingest["Index synchronization<br/>ingest.py"]
    Ingest --> Index["PostgreSQL pgvector table<br/>linux_runbooks"]
    Analysis -->|"Retrieve up to two documents"| Index
    Analysis -->|"Snapshot and runbook text"| LocalModel["LM Studio"]
    Analysis -.->|"Snapshot on configured fallback"| Camber["Camber Cloud"]

    Exporter["Prometheus exporter<br/>lda/exporter.py"] -->|"Samples CPU and memory separately"| Metrics
    Prometheus["Prometheus in Compose"] -->|"Scrapes every 15 seconds"| Exporter
    Prometheus -->|"Stores timestamped samples"| TSDB[("prometheus_data")]
```

The CLI and API call the same collector and diagnosis functions. Each request takes a fresh snapshot. The Prometheus exporter runs independently and exposes two gauges for CPU and memory. The host exporter listens on loopback port 9101. Prometheus uses Linux host networking to scrape it every 15 seconds and writes samples to a named volume. Its query UI listens on loopback port 9090.

### Linux Compose deployment

The API uses Linux host networking and binds to `127.0.0.1:8000`. This lets its client reach host LM Studio on loopback port 1234. PostgreSQL 16 runs in a separate container and publishes its database port on `127.0.0.1:5433` by default. Compose waits for the database health check before starting the API. Host networking shares the network namespace only. Process, filesystem, Docker socket, and journal visibility depend on the container configuration.

The [scrape configuration](prometheus.yml) assigns both gauges the job label `linux-host`. The exporter samples CPU over a one-second interval and then reads RAM usage. Prometheus records the exposed values on its own 15-second schedule. The [Compose service](compose.yaml) mounts `prometheus_data` at `/prometheus`, so a replacement container can query the existing time series. The diagnosis pipeline uses a fresh snapshot for each request. Historical samples are available separately through the Prometheus query API.

## Snapshot and health assessment

[The snapshot collector](lda/summary.py) schedules collectors together with `asyncio.gather()`. CPU sampling, process sampling, the Docker SDK, and subprocess calls run in worker threads. Memory and root filesystem measurements are short synchronous reads from `psutil`.

| Fields | What they describe |
|---|---|
| `cpu`, `memory`, `disk` | CPU use, load, core count, RAM, swap, and root filesystem usage |
| `network`, `docker`, `top_process` | DNS and ping results, Docker running count and availability, and up to three processes by sampled CPU usage |
| `health`, `journal_error` | Journal triage result and any journal read error |
| `actionable_issues`, `ignored_error`, `ignored_error_count` | Matched journal events, skipped or unmatched lines, and their combined ignored count |

Journal triage reads up to ten recent entries at error priority or higher. Case-insensitive rules recognize permission, DNS, service, disk, and network issues. Each actionable issue includes an error label, the original line, and a suggested check.

```mermaid
flowchart TD
    Read["Read recent journal errors"] --> Available{"Journal readable?"}
    Available -->|"No"| Unknown["health = unknown<br/>Include journal_error"]
    Available -->|"Yes"| Classify["Classify entries"]
    Classify --> Match{"Actionable issue found?"}
    Match -->|"Yes"| Degraded["health = degraded"]
    Match -->|"No"| Healthy["health = healthy"]
```

Health describes the sampled journal. CPU, memory, disk, network, and Docker observations remain available as separate fields for diagnosis. The journal and network subprocess calls have three-second timeouts. Docker client failures appear as `status: "unavailable"`.

## Runbook index

[Ingestion](ingest.py) scans `knowledge_base/` for nonempty Markdown files. Each file is one document in the `linux_runbooks` table, keyed by filename and stored alongside its 384-dimensional MiniLM embedding. An ingestion run upserts the current files before removing IDs that are absent from the directory. The upserts and deletions commit in one transaction. A transaction-scoped PostgreSQL advisory lock serializes ingestion writers. Compose stores database rows and cached FastEmbed model files in separate named volumes.

For diagnosis, the retrieval query prioritizes actionable issues and selected disk, memory, Docker, network, and CPU fields. A pgvector cosine-distance query returns up to two documents. A missing, empty, or unavailable index still allows the model to receive the snapshot.

## Diagnosis request

```mermaid
sequenceDiagram
    actor Operator
    participant Entry as CLI or FastAPI
    participant Collector as Snapshot collector
    participant Debug as Diagnosis pipeline
    participant Index as PostgreSQL
    participant Local as LM Studio
    participant Cloud as Camber Cloud

    Operator->>Entry: Request a diagnosis
    Entry->>Collector: Collect current snapshot
    Collector-->>Entry: Metrics and journal triage
    Entry->>Debug: Analyze snapshot
    Debug->>Index: Search runbooks with selected signals
    Index-->>Debug: Up to two documents when available
    Debug->>Local: Send snapshot and retrieved text

    alt LM Studio returns an analysis
        Local-->>Debug: Analysis
        Debug-->>Entry: Analysis text
    else LM Studio fails and Camber is configured
        Debug->>Cloud: Send snapshot
        alt Camber returns an analysis
            Cloud-->>Debug: Analysis
            Debug-->>Entry: Analysis text
        else Camber fails
            Debug-->>Entry: Diagnosis unavailable
        end
    else LM Studio fails with no Camber key
        Debug-->>Entry: Diagnosis unavailable
    end

    Entry-->>Operator: Analysis or provider error
```

`GET /summary` returns the snapshot as JSON. `GET /debug` returns `{"analysis": "..."}` or a 503 response on provider failure. The CLI prints equivalent results and uses exit code 1 for a provider failure. The LM Studio client uses `LM_STUDIO_TIMEOUT_SECONDS` (180 seconds by default) with retries disabled. The Camber HTTP client uses a 30-second timeout.

The LM Studio prompt contains the full snapshot, including sampled journal details, and the retrieved runbook text. With `CAMBER_API_KEY` set, the fallback receives the snapshot if LM Studio fails. Runbook text stays on the LM Studio path. The application returns recommendations for the operator to review and execute. The FastAPI application exposes diagnostic endpoints without application-level authentication, and the documented server command binds to localhost.

## Testing and evolution

The [regression tests](tests/test_diagnostics.py) exercise journal triage, CLI output, the FastAPI response contract, and provider fallback using mocks. With PostgreSQL running, `TEST_PGVECTOR=1 make test` also runs the [pgvector integration test](tests/test_pgvector.py) in a temporary schema. It exercises cosine ranking and synchronization with fixed vectors. The [Compose smoke test](README.md#docker-compose-on-linux) exercises the real embedding and chat models.

The first planned change is a replayable disk-space incident. Feed a synthetic journal line through the existing classifier, assemble the corresponding snapshot, and pass it to the same diagnosis function as a live run. Capture output from a local LM Studio model. The [roadmap](README.md#roadmap) outlines follow-up work on runbook sources, automated checks, and findings based on metrics.
