# Linux Debug Assistant

Linux Debug Assistant is a FastAPI service and CLI that collects CPU, memory, disk, network, process, Docker, and system journal information from a Linux host. It uses local Markdown runbooks to give a chat model context for its troubleshooting recommendations.

## Project status

The `lm-studio` branch runs the diagnostic API with PostgreSQL 16, pgvector, and a chat model served on the Linux host. The `lm-studio-v1` tag marks the tested local-model version. Use `git show lm-studio-v1` to inspect it. The live container test returned HTTP 200 from `/debug` with cloud fallback disabled. Local diagnosis requires no OpenAI API key.

The `prometheus-monitoring` branch adds host CPU and RAM history. The `prometheus-v1` tag marks the version tested for 15-second scrapes and persistence across container recreation.

## How it works

```mermaid
flowchart LR
    A[Linux diagnostics] --> S[System summary]
    S -->|/summary| U((User))
    S --> Q[(pgvector runbook index)]
    S --> L[LM Studio]
    Q -->|Up to two runbooks| L
    S -.->|If LM Studio fails and Camber is configured| C[Camber Cloud]
    L -->|/debug| U
    C --> U
```

The summary collects host metrics and scans recent error-level journal entries. It reports `degraded` when an entry matches an actionable issue, `healthy` when the journal read succeeds without a match, and `unknown` when the journal is unavailable. The `journal_error` field explains a failed read. Host metrics are reported separately from the journal assessment.

## Requirements

- Linux and Python 3.12 or later
- [uv](https://docs.astral.sh/uv/) for dependency management
- `journalctl`, `getent`, and `ping` for journal and network checks
- [LM Studio](https://lmstudio.ai/) for local AI diagnosis
- Journal read permissions for journal triage and Docker socket access for container counts
- `make` if you want to use the [Make shortcuts](#make-shortcuts)

## Setup

Run these commands from the project directory.

```sh
uv sync --locked
uv run --locked python cli.py summary
uv run --locked uvicorn main:app --reload
```

The API listens on <http://127.0.0.1:8000> by default. Interactive documentation is at <http://127.0.0.1:8000/docs>. Network checks resolve `google.com` and ping `8.8.8.8`.

### Docker Compose on Linux

Start LM Studio on the **host**. On first setup, install the chat model with `lms get google/gemma-3-1b` if it is missing from `lms ls`.

```sh
lms server start --port 1234
lms server status
lms ps
```

If Gemma is absent from `lms ps`, load the installed model:

```sh
lms load gemma-3-1b --identifier google/gemma-3-1b --context-length 8192
```

From the project directory, start the services and index the bundled runbooks. For local-only diagnosis, leave `CAMBER_API_KEY` unset in both the shell and `.env`.

```sh
docker compose up -d --build
docker compose exec linux-debug-assistant python ingest.py
curl http://127.0.0.1:8000/summary
```

To test the full diagnosis path from inside the running container:

```sh
docker compose exec -T linux-debug-assistant python -c 'import json, urllib.request; print(json.load(urllib.request.urlopen("http://127.0.0.1:8000/debug", timeout=210))["analysis"])'
```

The verified request took about 84 seconds on the development machine. If the endpoint returns HTTP 503, check `lms ps` and `docker compose logs --tail 30 linux-debug-assistant`. An `APITimeoutError` indicates that the model request exceeded its configured timeout. To stop the stack, run `docker compose down` and `lms server stop`.

The app reaches host LM Studio on port 1234 and PostgreSQL on loopback port 5433. Set `PGPORT`, `PGDATABASE`, `PGUSER`, and `PGPASSWORD` in `.env` to override the local development defaults (5433, linux_debug, assistant, assistant). Choose the database credentials before the first startup. Compose persists the database and the embedding model cache in named volumes. Rebuild the app and rerun ingestion after changing the bundled Markdown files. Existing installations can regenerate the index from those files.

With the database running, `TEST_PGVECTOR=1 make test` includes a database integration test in a temporary schema.

## Usage

| Method | Path | Returns |
|---|---|---|
| `GET` | `/` | `"Hello"` |
| `GET` | `/summary` | JSON containing host diagnostics and journal triage |
| `GET` | `/debug` | `{"analysis": "<model response>"}` or HTTP 503 if no configured provider returns an analysis |

```sh
curl http://127.0.0.1:8000/summary
curl http://127.0.0.1:8000/debug
```

The CLI can also collect a summary or request an analysis without starting FastAPI.

```sh
uv run --locked python cli.py summary
uv run --locked python cli.py debug
```

Docker reports `unavailable` when the SDK cannot query the daemon. The journal classifier reports matching permission, DNS, service, filesystem, and network errors under `actionable_issues`. Entries it skips or cannot classify appear under `ignored_error`. The repository includes a sample summary in `current_output.json`.

## AI diagnosis and runbooks

1. Start the LM Studio server and load a chat model.
2. Set `LM_STUDIO_MODEL` in `.env` to the model ID shown by LM Studio if it differs from the default.
3. Run `make ingest` to synchronize the Markdown files under `knowledge_base/` with PostgreSQL (start it first with `docker compose up -d pgvector`).
4. Run `uv run --locked python cli.py debug` or call `GET /debug`.

The runbooks cover disk space and high I/O wait, Docker container exit codes, and memory and swap pressure. Re-run `make ingest` after adding, changing, or removing a runbook. The first ingestion may download the local MiniLM embedding model. Diagnosis can still run when the index is empty or unavailable.

| Environment variable | Default | Purpose |
|---|---|---|
| `LM_STUDIO_URL` | `http://localhost:1234/v1` | OpenAI-compatible endpoint of LM Studio |
| `LM_STUDIO_TIMEOUT_SECONDS` | `180` | Time allowed for a local model response |
| `LM_STUDIO_MODEL` | `google/gemma-3-1b` | Chat model ID as reported by LM Studio |
| `CAMBER_API_KEY` | Unset | Enables the Camber fallback when LM Studio fails |
| `CAMBER_AGENT_TAG` | `@username.linux_debugger` | Camber agent that receives the request |

When the Camber fallback is enabled, it receives the system summary, including journal excerpts. Keep the key unset for local-only diagnosis. Review any recommended commands before running them.

## Prometheus exporter

Start the exporter on the Linux host from the project directory. Leave it running while collecting metrics.

```sh
uv run --locked python -m lda.exporter
```

In a second terminal, start Prometheus and check the exporter.

```sh
docker compose up -d prometheus
curl http://127.0.0.1:9101/metrics
```

Prometheus scrapes the host every 15 seconds. Open the [local Prometheus UI](http://127.0.0.1:9090) and query `system_cpu_usage_percent{job="linux-host"}` or `system_memory_usage_percent{job="linux-host"}`. Samples are stored in the Compose volume `prometheus_data` and survive container recreation. FastAPI continues to serve diagnostics on port 8000.

### Verify stored samples

After at least a minute of collection, query Prometheus for the raw timestamps and values of both gauges:

```sh
curl -fsSG http://127.0.0.1:9090/api/v1/query \
  --data-urlencode 'query={job="linux-host",__name__=~"system_(cpu|memory)_usage_percent"}[5m]' \
  | python3 -m json.tool
```

Each entry in `values` is a Unix timestamp and a percentage. In the `prometheus-v1` live test, four consecutive samples for each gauge had three gaps of exactly 15 seconds. To repeat the persistence check, record those timestamps, run `docker compose up -d --force-recreate --no-deps prometheus`, and repeat the query after the next scrape. Within the five-minute window, both series should contain their earlier samples and a newer one.

If either series is missing, check the [scrape target](http://127.0.0.1:9090/targets). The exporter runs on the host. After a host reboot, start it again before checking for fresh samples.

## Make shortcuts

| Command | Purpose |
|---|---|
| `make help` | List targets |
| `make install` | Install locked dependencies |
| `make run` | Start the FastAPI development server |
| `make cli` | Print the summary |
| `make cli cmd=debug` or `make cli COMMAND=debug` | Request an analysis |
| `make ingest` | Update the runbook index |
| `make test` | Run the regression suite |
| `make format` | Format Python files with Ruff |
| `make lint` | Run Ruff checks |
| `make clean` | Remove Python, pytest, and Ruff cache directories |

## Project structure

- `main.py` and `cli.py` provide the API and CLI.
- `lda/summary.py` combines the system collectors in `lda/`.
- `lda/llm.py` retrieves runbooks and calls the configured model provider.
- `ingest.py` indexes `knowledge_base/` into the PostgreSQL table `linux_runbooks`.
- `tests/` contains regression tests for the API, CLI, model fallback, and journal handling.

## Roadmap

1. **Build a reproducible disk-space demo.** Save a synthetic incident with `disk.used_percent` set to `99` and a journal entry containing `No space left on device`. Add a small replay command that runs the fixture through the same classification and diagnosis code as live data. Record a local LM Studio run that cites the disk evidence and suggests read-only checks such as `df -h` and `df -i`. The demo should work without filling the host disk or sending host logs to a cloud provider.
2. **Show which runbooks informed the diagnosis.** Return the retrieved filenames alongside the analysis in the CLI and API, and ask the model to distinguish observed evidence from possible causes. Verify that the disk incident lists `disk_runbook.md` and that diagnosis still works with an empty index.
3. **Automate checks on pull requests.** Add a Linux workflow that runs `uv sync --locked`, `make test`, and `make lint`.
4. **Add one finding based on metrics.** Start with a configurable disk-usage threshold. Report the observed usage and threshold in the finding, and test that the disk alert works when journal data is unavailable. Keep the journal assessment visible as its own signal.
