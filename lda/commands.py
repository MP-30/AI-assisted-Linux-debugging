from typing import ClassVar


class Commands:
    DNS_GOOGLE = ("getent", "hosts", "google.com")
    PING_GOOGLE = ("ping", "-c", "1", "8.8.8.8")
    JOURNAL_ERRORS = ("journalctl", "-p", "err", "-n", "10", "--no-pager")


class ActionableKeywords:
    ACTIONABLE_PATTERNS: ClassVar[dict[str, tuple[str, ...]]] = {
        "permission": (r"Permission denied",),
        "dns": (r"Host not found", r"Temporary failure in name resolution"),
        "service": (r"Failed to start", r"Unit .* failed"),
        "disk": (r"No space left on device", r"read-only file system"),
        "network": (r"Network is unreachable", r"Connection timed out"),
    }

    NON_ACTIONABLE_KEYWORDS = (
        "acpi",
        "intc",
        "intel_ish_ipc",
        "bios",
        "gdm:",
        "bluetoothd",
        "sap-server",
        "gnome-session",
    )
