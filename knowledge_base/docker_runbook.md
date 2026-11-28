# Docker Container Troubleshooting Runbook

## 1. Container Exited with Code 137
* **Symptom:** Container abruptly stops, `docker ps -a` shows `Exited (137)`.
* **Possible Causes:** The container process received SIGKILL. An out-of-memory event or a forced stop can cause this exit code.
* **Resolution Steps:**
  1. Check whether Docker recorded an OOM kill: `docker inspect --format '{{.State.OOMKilled}}' <container_name_or_id>`
  2. Check kernel logs for OOM events: `journalctl -k | grep -i oom`
  3. Use `docker stats --no-stream` to check current usage of running containers. Compare observed memory use with the configured limit before adjusting it.

## 2. Container Exited with Code 127
* **Symptom:** Container fails to start immediately.
* **Root Cause:** "Command not found" or missing entrypoint binary inside the container filesystem.
* **Resolution Steps:**
  1. Inspect container logs: `docker logs <container_name_or_id>`
  2. Verify entrypoint path in `Dockerfile`.
