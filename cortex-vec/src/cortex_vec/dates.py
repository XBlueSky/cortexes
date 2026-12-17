"""Page dates for recency ranking: frontmatter dates merged with git history."""
import datetime
import subprocess

_FM_KEYS = ("updated", "created", "date")
_MARK = "\x00commit\x00"


def _as_date(value):
    """Return 'YYYY-MM-DD' for a YAML date/datetime/string, '' if it is not one."""
    if isinstance(value, datetime.datetime):
        return value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, str):
        try:
            return datetime.date.fromisoformat(value.strip()[:10]).isoformat()
        except ValueError:
            return ""
    return ""


def page_date(fm, git_date=""):
    """Latest of the frontmatter dates and `git_date`; '' when none is usable.

    Broadcast edits pages without bumping `updated`, so the last commit is
    the only trace of those edits -- hence the max rather than a preference.
    """
    found = [_as_date(fm.get(k)) for k in _FM_KEYS] + [_as_date(git_date)]
    found = [d for d in found if d]
    return max(found) if found else ""


def git_dates(vault):
    """{rel_path: last-commit 'YYYY-MM-DD'} for Notes/ and Projects/; {} on failure.

    One `git log` pass, newest first, so the first sighting of a path is its
    last commit.
    """
    try:
        out = subprocess.run(
            ["git", "-C", str(vault), "-c", "core.quotePath=false", "log",
             "--format=%x00commit%x00%cs",
             "--name-only", "--", "Notes", "Projects"],
            capture_output=True, text=True, check=True, timeout=60,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    dates = {}
    current = ""
    for line in out.splitlines():
        if line.startswith(_MARK):
            current = line[len(_MARK):]
        elif line and current:
            dates.setdefault(line, current)
    return dates


def upsert_git_date(vault, rel_path):
    """Date to index a page being upserted: today if it has uncommitted changes
    (it is being written right now), else its last commit; '' on failure."""
    try:
        dirty = subprocess.run(
            ["git", "-C", str(vault), "status", "--porcelain", "--", rel_path],
            capture_output=True, text=True, check=True, timeout=30,
        ).stdout.strip()
        if dirty:
            return datetime.date.today().isoformat()
        return subprocess.run(
            ["git", "-C", str(vault), "log", "-1", "--format=%cs", "--", rel_path],
            capture_output=True, text=True, check=True, timeout=30,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""
