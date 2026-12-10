# Linux Debug Assistant interview preparation

Use these questions to practice explaining the project in your own words. Start with the short pitch, then trace one real code path and discuss a limitation, its impact, and how you would test an improvement. The answers describe the current repository. Questions phrased as “How would you” cover proposed work.

- [Project overview and ownership](#project-overview-and-ownership)
- [Linux diagnostics and observability](#linux-diagnostics-and-observability)
- [Python, concurrency, and the API](#python-concurrency-and-the-api)
- [RAG, pgvector, and model providers](#rag-pgvector-and-model-providers)
- [Security, reliability, and deployment](#security-reliability-and-deployment)
- [Testing and reproducibility](#testing-and-reproducibility)
- [Troubleshooting scenarios](#troubleshooting-scenarios)
- [Trade-offs, Git, and behavioral questions](#trade-offs-git-and-behavioral-questions)
- [Demo rehearsal](#demo-rehearsal)

## Project overview and ownership

### 1. Tell me about this project in 30 seconds.

Linux Debug Assistant collects Linux host metrics and recent journal errors through a CLI or FastAPI. It classifies known failure patterns and retrieves relevant troubleshooting runbooks from a local pgvector index. LM Studio uses the snapshot and runbooks to suggest likely causes and diagnostic checks. The summary works independently of the model, and the operator reviews any recommended action.

### 2. What problem does it solve, and who would use it?

A developer or operator investigating a Linux host often checks CPU, memory, disk, Docker, networking, and logs in separate tools. The assistant puts those observations in one JSON snapshot and uses the runbooks to give the operator a starting point for diagnosis.

### 3. What makes this an AIOps project?

The application combines operational telemetry, rule-based log triage, and model-assisted diagnosis. Its current scope is on-demand troubleshooting for one host. It has no continuous incident detector or automatic remediation workflow.

### 4. Walk me through the architecture.

`cli.py` and `main.py` both call `full_summary()`. For a debug request, they pass the resulting dictionary to `llm_debug()`. That function retrieves local runbooks and calls LM Studio, with an optional Camber fallback. `ingest.py` synchronizes Markdown files with pgvector. The Prometheus exporter is a separate process. See the [architecture diagram](design.md#architecture).

### 5. Why offer both a CLI and an API?

The CLI is useful on a terminal or over SSH and can print JSON for scripts. FastAPI gives another application access to the same diagnostics over HTTP. Both call the same collection and analysis functions, so the behavior stays aligned.

### 6. Which parts are deterministic, and which depend on the model?

Collection reads a changing host, but the journal classification rules and status mapping are deterministic for a fixed input. PostgreSQL ranks runbooks by cosine distance from the current index. The model generates text that can vary between runs, so evaluate whether its answer uses the evidence and proposes useful checks.

### 7. What did you personally contribute?

Choose changes you can point to in your own commits and explain the reason for each. Examples in this repository include restoring the async CLI and API paths, making journal failures visible, and making runbook ingestion repeatable. For each contribution, show one concrete bug or requirement and the verification that followed.

### 8. What can you demonstrate today?

You can show a live JSON snapshot, the FastAPI routes, runbook indexing, and the regression suite. The automated provider tests use mocks. In the live test, a request from inside the app container returned HTTP 200 with cloud fallback disabled. Gemma took about 84 seconds for that request. Use the [Compose walkthrough](README.md#docker-compose-on-linux) to rehearse it.

## Linux diagnostics and observability

### 9. What does the Linux snapshot contain?

It includes CPU usage, core count and load, memory and swap usage, root filesystem usage, DNS and ping results, the busiest sampled processes, running Docker container count and availability, and recent actionable or ignored journal entries.

### 10. How do you measure CPU usage, and how does it differ from load average?

The CPU collector uses `psutil.cpu_percent(interval=1)` and reports the host-wide utilization over that sample. Load averages cover one, five, and fifteen minutes. On Linux they reflect runnable tasks and tasks in uninterruptible sleep, so interpreting them requires context such as core count and possible I/O delays.

### 11. How are the top processes selected? Can one process exceed 100% CPU?

The process collector primes per-process CPU counters, waits about half a second, samples again, and sorts the results by CPU percentage. It handles processes disappearing or becoming inaccessible. A multithreaded process can exceed 100% because per-process CPU usage can represent work on more than one core.

### 12. Is swap usage by itself a sign of memory pressure?

Swap can retain pages after a period of pressure. Use available RAM and current swap-in and swap-out activity to judge whether the machine is struggling now. The current summary reports RAM and swap percentages. `vmstat 1 5` can provide follow-up evidence.

### 13. Why can a process get “No space left on device” when the disk shows free space?

The affected filesystem can run out of inodes, or the application can write to a different mount than the one being measured. Check the affected path with `df -h /path`, `df -i /path`, and `findmnt -T /path`. The current collector measures the root filesystem.

### 14. What is the difference between the DNS and ping probes?

The DNS probe runs `getent hosts google.com`, which uses the host’s configured name resolution mechanisms. The ping probe sends ICMP to `8.8.8.8`. DNS failure with IP reachability suggests looking at name resolution. A failed ping can also reflect ICMP filtering, so neither probe establishes the health of every service.

### 15. What Docker information does the project collect?

It asks the Docker SDK for running containers and reports the count. A client or request failure returns an `unavailable` status. Interpret the count together with that status. The collector currently provides no stopped-container inspection, per-container metrics, or Docker health-check details.

### 16. Does Docker exit code 137 prove an out-of-memory event?

Exit code 137 commonly indicates that the process received `SIGKILL`. An OOM event is one possible cause. Check `.State.OOMKilled` with Docker inspect and compare container and kernel logs. The Docker runbook explains this distinction.

### 17. How does the assistant read system logs?

It runs `journalctl -p err -n 10 --no-pager` to read up to ten recent entries at error priority or higher. The subprocess has a three-second timeout. The output depends on the journal and the permissions of the service account.

### 18. How does log classification work?

The classifier checks case-insensitive patterns for permission, DNS, service, disk, and network issues. The first matching category supplies the issue label and suggested action. If no rule matches, known noise goes under `Non_actionable` and other lines go under `Not_matched`.

### 19. What do `healthy`, `degraded`, and `unknown` mean?

`Degraded` means a sampled journal entry matched a rule. `Healthy` means the journal read succeeded and the sampled entries yielded no actionable match. `Unknown` means the journal assessment failed, and `journal_error` explains why. These values describe journal triage. Host metrics are separate observations.

### 20. Why can this journal classifier produce false positives or miss incidents?

A log line can quote an error that has already been resolved, and the sample can miss older events or messages outside the rule set. I would add fixtures for representative false positives, make the time window explicit, and check repeated events before changing the severity rules.

### 21. How does the Prometheus exporter fit into the design?

It runs separately and exposes CPU and memory utilization as gauges because the values can rise or fall. Prometheus can scrape the endpoint over time. The main API takes snapshots on demand. Compose runs Prometheus with a 15-second scrape interval and persistent storage. The host exporter listens on port 9101 and FastAPI on port 8000.

**How did you verify the 15-second interval and persistence?** I queried the Prometheus HTTP API for the raw CPU and RAM samples. Four consecutive timestamps in each series gave three 15-second intervals. I then recreated only the Prometheus container and queried both series again. The earlier timestamp–value pairs were still present, alongside fresh samples. The [README](README.md#verify-stored-samples) includes the query and recreation command.

## Python, concurrency, and the API

### 22. Walk me through `GET /debug` at the function level.

The FastAPI handler awaits `full_summary()` and passes the dictionary to `llm_debug()`. The diagnosis function builds a retrieval query and a prompt, requests a completion, and returns text. The handler wraps successful output in an `analysis` field and maps `DebugUnavailable` to HTTP 503.

### 23. Why use `asyncio.gather()` for collection?

CPU sampling, network checks, Docker, and the journal can wait independently. `asyncio.gather()` schedules the collector coroutines together, which overlaps their waiting periods. It returns results in the order the coroutines were passed.

### 24. Is an `async def` inherently nonblocking? Where do threads help?

Synchronous work inside a coroutine still occupies the event-loop thread until it returns. The app uses `asyncio.to_thread()` for blocking calls such as CPU sampling, Docker SDK requests, subprocess calls, process sampling, and pgvector lookup. Memory and disk readings are short synchronous calls in the current code.

### 25. What was wrong with returning `llm_debug(summary)` directly?

An async function call creates a coroutine object. The endpoint must await it to receive its string result. Trying to serialize the coroutine can fail, and leaving it unawaited can produce a runtime warning. The regression test asserts that the model function is awaited with the collected summary.

### 26. How does the CLI enter and exit async code?

The CLI parses its arguments inside `main()` and calls `asyncio.run()` once. `run_command()` awaits collection and diagnosis. The summary prints JSON. A diagnosis provider failure goes to stderr and returns exit status 1.

### 27. What happens if one coroutine in `gather()` fails?

The collector handles expected journal, Docker, and network failures where they occur and returns status information. An unexpected exception can still propagate from `gather()` and fail the request. If more isolation were required, I would define an explicit result schema for each collector and test degraded responses.

### 28. What happens if a request is cancelled during a worker-thread operation?

Cancelling an awaiting coroutine does not generally stop a synchronous function already running in the thread. The subprocess and Docker calls have their own timeouts. Under heavier traffic I would add concurrency limits and a request-level deadline and test what work continues after cancellation.

### 29. What is the difference between concurrency and parallelism here?

Async concurrency lets independent operations overlap when they wait. The worker threads also let blocking calls proceed without occupying the event-loop thread. For CPU-intensive Python work, I would measure it and consider a process or dedicated worker if it became a bottleneck.

### 30. Why FastAPI and Uvicorn?

FastAPI provides routing, HTTP responses, and interactive OpenAPI documentation. Uvicorn runs the app as an ASGI server, which supports the async handlers. The application keeps those handlers small and delegates Linux and model behavior to the `lda` modules.

### 31. What are the endpoint contracts and failure signals?

`GET /` returns a simple response. `GET /summary` returns the snapshot dictionary. `GET /debug` returns `{"analysis": "..."}` or HTTP 503 on a handled provider failure. The CLI signals the same provider failure through stderr and exit code 1.

### 32. Why 503 instead of 500, and would you keep debug as GET?

503 communicates that the diagnosis service is unavailable because its dependencies cannot supply an answer. I would consider an authenticated POST for a public API because diagnosis can be costly and can send diagnostics to a configured external service. That would allow the caller to request the operation explicitly.

### 33. What would Pydantic response models add?

They would document and validate response shapes, particularly nullable journal errors and collector availability. I would add models using the current field names first and use contract tests to catch accidental changes for CLI or API consumers.

### 34. How would you keep dependency handling reproducible?

`pyproject.toml` declares the Python version and dependencies. `uv.lock` records the resolved dependency graph, and `uv sync --locked` installs against it. Ruff is in the dev group. I would audit unused direct dependencies before removing any package and then rerun the suite from a clean install.

## RAG, pgvector, and model providers

### 35. What is RAG, and how does this project use it?

Retrieval-augmented generation searches external knowledge at request time and adds matching content to a model prompt. Here, the system retrieves Linux runbooks related to the snapshot and sends them with the diagnostics to LM Studio. Updating knowledge means updating the runbooks and re-indexing them.

### 36. Why use a local model with runbooks?

The model can interpret a snapshot and explain the result in ordinary language. The runbooks provide project-specific troubleshooting steps. A default local LM Studio endpoint keeps the primary diagnosis on the host, and the operator can update the docs without training a new model.

### 37. What is an embedding? What is the difference between an embedding model and a chat model?

An embedding maps text to a vector used for similarity search. FastEmbed runs the same MiniLM model for ingestion and retrieval, producing 384-dimensional vectors. PostgreSQL compares them using pgvector. The chat model consumes text from the summary and retrieved documents and produces the diagnosis.

### 38. Why use pgvector instead of a plain-text search?

PostgreSQL stores the text, filename, and embedding in one row. pgvector supplies cosine-distance search, and database transactions keep the runbooks consistent during updates. Vector retrieval can match related wording. For three runbooks, keyword search is a viable baseline and may be easier to debug. I would compare retrieval results on labeled incident examples before expanding the stack.

### 39. What does ingestion store, and why use filenames as IDs?

Each nonempty Markdown file becomes one row in the `linux_runbooks` table. Its filename is the primary key. Filenames give ingestion a stable key across repeated runs and avoid depending on directory order.

### 40. What happens when a runbook is added, edited, renamed, or deleted?

Ingestion upserts the current files and then removes index IDs absent from the source directory. An edit updates the entry with the same filename. A rename adds the new ID and removes the old ID. If the source directory itself is missing, ingestion raises an error before changing the index.

### 41. Is ingestion atomic? What if two processes run it at the same time?

All database changes run in one transaction. If ingestion fails midway, PostgreSQL rolls back the changes and readers can still query the previously committed runbooks. A transaction-scoped advisory lock makes concurrent ingestion jobs take turns writing.

### 42. Why store one document per runbook? When would you split it?

The current runbooks are short, and a full file keeps the procedure and caveats together. If files grow and cover unrelated incidents, I would chunk by heading, preserve the filename and section title as metadata, and evaluate whether shorter context improves retrieval.

### 43. What does the retrieval query include?

For a dictionary summary, it includes actionable issues and the disk, memory, Docker, network, and CPU fields when present. This focuses search on diagnostic signals. The full JSON snapshot still goes into the local diagnosis prompt.

### 44. Why retrieve two results, and what if both are irrelevant?

The code retrieves up to two documents to provide context without including the entire index. The current lookup does not enforce a relevance cutoff. I would evaluate a small set of incident queries, tune retrieval depth, and add a way to omit results when the evidence for a match is weak.

### 45. How would you evaluate retrieval independently from generation?

Create labeled incidents with the expected runbook filenames. Measure whether the correct runbook appears among the first results, and include queries that should have no match. This helps locate retrieval failures before changing the chat model or its prompt.

### 46. What happens if the pgvector table is missing, empty, or inaccessible?

The lookup returns a no-runbook message, and LM Studio can still analyze the snapshot. Unexpected lookup errors are logged by type. The summary route does not need to perform a pgvector lookup.

### 47. What happens when you change the embedding model?

Index documents and query vectors need to share the same embedding space. I would build a fresh index with the new embedding function, check retrieval on the labeled incidents, and only then move the application to the new index.

### 48. How does the prompt reduce unsupported diagnoses?

It frames the snapshot and runbooks as reference data, asks for plausible causes tied to observations, and encourages the model to state what evidence is missing. It prefers read-only diagnostic checks. I would measure whether answers cite real observations and separate facts from hypotheses.

### 49. Does the API return runbook citations or structured model output?

The current API returns analysis text. PostgreSQL stores the filename as the primary key, but the application does not return it with the answer. A future response could include retrieved filenames and structured fields for evidence, hypotheses, and next checks.

### 50. What does “OpenAI-compatible” mean here?

The app uses the OpenAI Python client to call a compatible chat completions endpoint at `LM_STUDIO_URL`. By default that endpoint is `http://localhost:1234/v1`. LM Studio serves the requested model, selected by `LM_STUDIO_MODEL`. Compatibility describes the request and response shape.

### 51. How does the fallback work?

The application first awaits LM Studio. If that provider fails and `CAMBER_API_KEY` is set, it calls the configured Camber agent. Camber receives the snapshot. The retrieved runbook text is used on the LM Studio path. If the available providers fail, the app reports diagnosis unavailable.

### 52. Why choose RAG instead of fine-tuning?

The information that changes is mainly operational guidance in the runbooks. Editing Markdown and re-indexing is a direct way to update it. Fine-tuning would require examples, training, and separate evaluation. I would consider it if there were a demonstrated behavior problem that retrieval and prompting could not solve.

## Security, reliability, and deployment

### 53. What data can leave the host?

The default LM Studio URL points to localhost, and a configurable URL determines where its request goes. When Camber fallback is configured and used, it receives the snapshot, which can include journal excerpts and process names. The network collector also performs its configured DNS and ping probes.

### 54. How are secrets configured?

The project reads settings from environment variables or a local `.env` file. `CAMBER_API_KEY` is used for the Camber request and should stay out of Git, logs, and demo output. I would use a managed secret source and rotate credentials when deploying it for a team.

### 55. How would you handle prompt injection in a journal entry or runbook?

Treat both as untrusted input. Keep model output advisory and validate structured fields before presenting them to clients. I would test with log lines containing adversarial instructions, isolate prompt instructions from data, and add redaction and input limits. The current application never executes model-suggested commands.

### 56. Why use fixed argument lists for Linux commands?

The subprocess calls pass explicit argument sequences, which avoid shell interpretation and keep the checks predictable. The current commands are chosen by the application. I would keep that boundary if adding configurable probe targets.

### 57. How would you expose this to a team?

The documented workflow serves FastAPI on localhost. Before wider access, I would add authentication, access controls, request limits, and logs that avoid raw diagnostics. I would also make cloud data sharing explicit and review the service account’s journal and Docker permissions.

### 58. How should access to Docker and the journal be handled?

Run the assistant under an account with the permissions it needs and consider whether each collector is necessary for a deployment. Docker socket access is highly privileged. If Docker inspection is optional, allow the collector to report unavailability and keep the rest of the summary usable.

### 59. What happens if a dependency is slow? Would you retry?

Journal and network subprocesses have their own timeouts, and LM Studio has a configurable 180-second HTTP timeout. Camber uses 30 seconds. LM Studio client retries are disabled, so the fallback can proceed after failure. For a shared service, I would set an overall request deadline and use bounded retries only for transient failures.

### 60. How would you monitor the assistant itself?

Track snapshot and diagnosis latency, outcome counts, collector availability, lookup failures, and the frequency of provider fallback. Use counters for events and a histogram for latency. The existing exporter exposes host CPU and memory gauges. Service-level metrics would be an extension.

## Testing and reproducibility

### 61. What tests do you have today?

The repository has nine regression tests covering journal classification and availability, preservation of metrics when the journal fails, CLI output and error handling, FastAPI debug behavior, and provider fallback. See [the test suite](tests/test_diagnostics.py).

### 62. Why mock the model provider?

Mocking verifies await behavior, prompt routing, and error handling with predictable responses. It avoids needing a live model and helps the automated suite run without sending host data to a provider. A separate locally rehearsed smoke test verifies the real model connection.

### 63. What is the difference between the API tests and a live integration test?

The API tests exercise the app through FastAPI’s test client while controlling collection and model behavior. A live integration test runs the server and hits its HTTP endpoint with the actual dependencies configured. Each answers a different question about the system.

### 64. How would you test repeatable pgvector ingestion?

The [integration test](tests/test_pgvector.py) uses an isolated PostgreSQL schema and fixed embeddings. Run it alongside the nine regression tests with `TEST_PGVECTOR=1 make test` while the database is running. Ingest a small fixture directory twice and verify stable IDs. Then edit a file, remove another one, and check that the changed content is retrievable and the removed ID is absent.

### 65. How would you compare two models for this project?

Use identical labeled snapshots and runbooks, then compare accuracy, evidence grounding, usefulness of the proposed checks, latency, and frequency of unsupported claims. Include missing-data cases and a case where the correct answer is to request more evidence.

### 66. What would GitHub Actions run?

On a Linux runner, install the locked dependencies and run `make test` and `make lint`. Treat a real LM Studio run as a separate manual smoke test. The workflow and repeatable model demo are roadmap items.

### 67. Why use Ruff and a Makefile?

Ruff checks code quality and formatting. The Makefile gives developers and CI the same entry points for testing, linting, and indexing. The Make targets use the locked environment so contributors can run the same commands locally.

### 68. How would you test timeout and failure paths?

Mock a subprocess timeout, an inaccessible journal, or a provider error and assert the documented status. Add an end-to-end test with a controlled slow dependency to verify elapsed time and fallback behavior. Keep the timing assertions broad enough for slower runners.

## Troubleshooting scenarios

### 69. The summary says `healthy` but disk usage is 99%. Is this a bug?

It follows the current journal-based health definition. The separate disk field still shows 99% usage. I would add a configurable filesystem finding with the observed percentage and threshold and keep journal availability visible on its own.

### 70. A user gets `unknown` with an empty actionable issue list. What do you check first?

Read `journal_error` and verify whether the same account can run the journal query. A missing command, timeout, absent journal, or insufficient privileges can prevent classification. Use the other metrics while investigating the journal.

### 71. DNS lookup fails while ping succeeds. What is your next step?

Verify the hostname with `getent hosts`, then inspect the resolver configuration and check `resolvectl status` if systemd-resolved is in use. A working ICMP probe establishes reachability to that IP. It leaves the resolver and the application’s actual destination open for investigation.

### 72. `/summary` works, but `/debug` returns 503. How do you narrow it down?

The summary route confirms collection is working. Check whether LM Studio is reachable at the configured URL and whether the configured chat model is loaded. Review the provider failure type in the server logs and verify the Camber configuration if fallback is expected.

### 73. The model recommends a fix unrelated to the incident. Where could the problem be?

Check the snapshot and derived search query first. Then inspect the retrieved text to see whether the expected runbook was selected. If retrieval was correct, replay the same input and evaluate whether the prompt or model produced unsupported reasoning.

### 74. A runbook change does not appear in the answer. What do you check?

Verify that `make ingest` succeeded and that the ingester and API use the same PostgreSQL database. With Compose, rebuild the image after editing Markdown and rerun ingestion inside the app container. Inspect the indexed document by filename and test the same query again. If the updated document is retrieved, check whether the model omitted that part of the context.

### 75. Docker shows zero containers with `status: "unavailable"`. How do you investigate?

Check access to the Docker socket and daemon using the application’s service account, and check the Docker environment that the process sees. The status is the key evidence. An unreachable SDK cannot establish the true running count.

### 76. High load average shows up with modest CPU utilization. What might explain it?

The metrics use different time windows. Some tasks may also be waiting on storage or another resource while contributing to Linux load. Check the trend, process states, and I/O metrics before concluding that CPU is the bottleneck.

### 77. The app starts, but the Prometheus exporter says the port is in use. Why?

Check which process already owns port 9101 with `ss -ltnp 'sport = :9101'`. A running exporter already serves metrics at that address. The API uses port 8000.

### 78. How would you demonstrate a full filesystem incident without filling a real disk?

Create synthetic input with 99% root usage and an error line saying `No space left on device`. Replay the line through the classifier and pass the resulting snapshot through retrieval and local diagnosis. Verify that the answer uses the disk evidence and suggests checks for filesystem blocks and inodes. The replay command is planned work.

## Trade-offs, Git, and behavioral questions

### 79. What is the biggest limitation today?

The app is a single-host, on-demand snapshot tool. Journal triage samples a small window and recognizes predefined patterns, while the model produces suggestions from incomplete evidence. A reproducible incident demo is the next step toward showing how well the complete system behaves.

### 80. How would you scale to multiple hosts?

Place a small collector on each host and send authenticated, versioned snapshots to a central service. Keep host identity, collection time, per-collector status, and retention rules explicit. I would independently limit inference concurrency because its costs differ from collection.

### 81. What would you cache, and what would you keep fresh?

A short, timestamped snapshot cache or single-flight collection could reduce repeated CPU sampling and probes under load. Runbook retrieval results could be cached against an index version. Each caller should be able to see the snapshot time and decide whether the evidence is fresh enough.

### 82. If you had one more week, what would you do first?

Build one replayable disk incident and verify a real local model response. Then return the retrieved runbook filenames so an interviewer can trace the result. The [roadmap](README.md#roadmap) also covers pull request checks and a finding based on a disk threshold.

### 83. Describe a bug you diagnosed and how you verified the fix.

One example is the debug handler returning an unawaited coroutine. Explain how the async function’s return value reached the HTTP serialization path, then show the handler awaiting it and the test asserting it was awaited with the expected snapshot. Use your own account of what you observed.

### 84. Describe the merge and rebase conflicts you encountered.

The branch merge had a modify/delete conflict on a generated PyCharm settings file. The later rebase overlapped in the README, Makefile, CLI, and API entry point. An interview answer can explain why generated IDE metadata was excluded, which interfaces were preserved, and how tests and lint verified the source resolution.

### 85. What is the difference between a merge and a rebase?

A merge combines histories and can create a commit with both branches as parents. A rebase replays commits onto a different base and gives the replayed commits new IDs. I would avoid rewriting a shared branch unless everyone involved has agreed on the workflow.

### 86. How did the separate Git worktree help?

The separate checkout held the merge resolution while the original PyCharm checkout still contained uncommitted refinements. Both checkouts shared the repository’s objects but had their own working files and index state. That let the merge and the refinement commit be verified as separate changes.

### 87. What trade-off did you make that you would revisit?

The current implementation indexes one file per runbook and retrieves up to two candidates. That keeps the first version small. With more runbooks and incident examples, I would measure whether heading-based chunks or keyword search improve retrieval before changing the index format.

### 88. How would you explain the project’s impact without inventing performance numbers?

Describe what it demonstrably does and show a transcript or test result. For example, it gathers multiple host signals into one JSON snapshot and uses the runbooks to suggest checks. To claim it reduces diagnosis time, run a comparison on a defined set of incidents and report the measured result.

## Demo rehearsal

1. Run `uv sync --locked` and `make test`. Have the passing output available.
2. Run `uv run --locked python cli.py summary`. Explain the distinction between the journal assessment and host metrics. Sanitize host details before sharing a transcript or screenshot.
3. Open the [design diagrams](design.md) and trace `GET /debug` from `main.py` through `lda/summary.py` and `lda/llm.py`. Point to a runbook and explain how its filename becomes the PostgreSQL primary key.
4. For a live local-model demo, start LM Studio, choose the configured model, run `make ingest`, and rehearse the analysis with sample data you can share. Confirm that the LM Studio endpoint is local and leave the Camber key unset. Keep a sanitized transcript available for an offline interview.
5. Close with one limitation and one change you would ship next. A replayable disk incident is a concrete first milestone, and [the roadmap](README.md#roadmap) lists what follows.
