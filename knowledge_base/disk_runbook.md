# Linux Disk Space & High I/O Wait Runbook

## 1. Filesystem Full (100% Usage / No Space Left on Device)
* **Symptom:** Disk space at 95%+ or applications throwing `No space left on device` errors.
* **Resolution Steps:**
  1. Check disk space usage across mounts: `df -h`
  2. Check whether the filesystem has run out of inodes: `df -i`
  3. Identify large log files and check journal usage: `sudo du -ah /var/log | sort -rh | head -n 10` and `journalctl --disk-usage`
  4. Review Docker storage usage with `docker system df -v`. Confirm what can be removed and verify applicable retention or backup requirements before deleting data.

## 2. High Disk I/O Wait (%iowait)
* **Symptom:** CPU utilization shows high `%iowait` while CPU usage remains low.
* **Resolution Steps:**
  1. Identify processes causing high disk read/write: `sudo iotop -o`
  2. Check disk health and SMART status: `sudo smartctl -a /dev/sda`
