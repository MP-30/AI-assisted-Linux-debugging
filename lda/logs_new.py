import re

from lda.commands import ActionableKeywords

ISSUE_DETAILS = {
    "permission": ("Permission issue", "Check file ownership and permissions"),
    "dns": ("DNS resolution failed", "Check /etc/resolv.conf or systemd-resolved"),
    "service": ("Service failed", "Check systemctl status <service>"),
    "disk": (
        "Filesystem issue",
        "Check disk and inode usage with df -h and df -i. Review mount options with findmnt.",
    ),
    "network": (
        "Network connectivity issue",
        "Check local interfaces and routes with ip link and ip route",
    ),
}


def classify_log(logs):
    actionable = []
    ignored = {"Non_actionable": [], "Not_matched": []}

    for log in logs:
        for issue_type, patterns in ActionableKeywords.ACTIONABLE_PATTERNS.items():
            if any(re.search(pattern, log, re.IGNORECASE) for pattern in patterns):
                actionable.append({"type": issue_type, "log": log})
                break
        else:
            lower_log = log.lower()
            if any(
                keyword in lower_log
                for keyword in ActionableKeywords.NON_ACTIONABLE_KEYWORDS
            ):
                ignored["Non_actionable"].append(log)
            else:
                ignored["Not_matched"].append(log)

    return actionable, ignored


def extract_actionable_issues(actionable_logs):
    issues = []
    for item in actionable_logs:
        error, suggested_action = ISSUE_DETAILS[item["type"]]
        issues.append(
            {
                "error": error,
                "details": item["log"],
                "suggested_action": suggested_action,
            }
        )
    return issues
