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


def page_created(fm, git_first=""):
    """Earliest of frontmatter `created`/`date` and the first commit; '' if none."""
    found = [_as_date(fm.get(k)) for k in ("created", "date")] + [_as_date(git_first)]
    found = [d for d in found if d]
    return min(found) if found else ""


def git_date_spans(vault):
    """{rel_path: (first, last) commit 'YYYY-MM-DD'}; {} on failure.

    One `git log` pass, newest first: the first sighting of a path is its
    last commit, the final sighting its first.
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
    spans = {}
    current = ""
    for line in out.splitlines():
        if line.startswith(_MARK):
            current = line[len(_MARK):]
        elif line and current:
            spans[line] = (current, spans[line][1] if line in spans else current)
    return spans


def upsert_git_span(vault, rel_path):
    """(first, last) commit dates for a page being upserted, ('', '') on failure.

    A page with uncommitted changes is being written right now, so its last
    date is today (and so is its first, if it was never committed).
    """
    try:
        dirty = subprocess.run(
            ["git", "-C", str(vault), "status", "--porcelain", "--", rel_path],
            capture_output=True, text=True, check=True, timeout=30,
        ).stdout.strip()
        # No check: `git log` fails in a repo with no commits yet.
        commits = subprocess.run(
            ["git", "-C", str(vault), "log", "--format=%cs", "--", rel_path],
            capture_output=True, text=True, timeout=30,
        ).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return "", ""
    today = datetime.date.today().isoformat()
    first = commits[-1] if commits else today
    last = today if dirty or not commits else commits[0]
    return first, last
