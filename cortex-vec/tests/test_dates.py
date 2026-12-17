import datetime
import subprocess

from cortex_vec import dates


def _git(repo, *args, when="2026-03-01T12:00:00"):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                   env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@x",
                        "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when,
                        "PATH": "/usr/bin:/bin:/usr/local/bin"})


def test_page_date_takes_latest_of_frontmatter_and_git():
    fm = {"created": datetime.date(2026, 1, 1), "updated": "2026-03-04"}
    assert dates.page_date(fm, "2025-12-31") == "2026-03-04"
    assert dates.page_date(fm, "2026-05-01") == "2026-05-01"


def test_page_date_accepts_datetime_and_ignores_garbage():
    fm = {"date": datetime.datetime(2026, 2, 3, 10, 0), "updated": "not a date",
          "created": 42}
    assert dates.page_date(fm) == "2026-02-03"


def test_page_date_empty_when_nothing_usable():
    assert dates.page_date({}) == ""
    assert dates.page_date({"created": "soon"}, "") == ""


def test_page_created_takes_earliest():
    fm = {"created": "2026-02-01", "date": datetime.date(2026, 3, 1), "updated": "2025-01-01"}
    assert dates.page_created(fm, "2026-04-01") == "2026-02-01"
    assert dates.page_created({}, "2026-04-01") == "2026-04-01"
    assert dates.page_created({}) == ""


def test_git_spans_first_and_last_commit(tmp_path):
    _git(tmp_path, "init", "-q")
    page = tmp_path / "Notes" / "a.md"
    page.parent.mkdir(parents=True)
    page.write_text("a", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "one")
    page.write_text("b", encoding="utf-8")
    _git(tmp_path, "commit", "-qam", "two", when="2026-05-02T12:00:00")
    assert dates.git_date_spans(tmp_path) == {"Notes/a.md": ("2026-03-01", "2026-05-02")}
    assert dates.upsert_git_span(tmp_path, "Notes/a.md") == ("2026-03-01", "2026-05-02")


def test_upsert_span_for_new_file_is_today(tmp_path):
    _git(tmp_path, "init", "-q")
    (tmp_path / "Notes").mkdir()
    (tmp_path / "Notes" / "new.md").write_text("x", encoding="utf-8")
    today = datetime.date.today().isoformat()
    assert dates.upsert_git_span(tmp_path, "Notes/new.md") == (today, today)


def test_git_spans_unicode_names(tmp_path):
    _git(tmp_path, "init", "-q")
    page = tmp_path / "Notes" / "X" / "中文 頁面.md"
    page.parent.mkdir(parents=True)
    page.write_text("a", encoding="utf-8")
    (tmp_path / "Raw.md").write_text("not scanned", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "init")

    got = dates.git_date_spans(tmp_path)

    assert got == {"Notes/X/中文 頁面.md": ("2026-03-01", "2026-03-01")}


def test_git_spans_failure_is_empty(tmp_path):
    assert dates.git_date_spans(tmp_path / "not-a-repo") == {}


def test_upsert_git_date_today_when_dirty(tmp_path):
    _git(tmp_path, "init", "-q")
    page = tmp_path / "Notes" / "a.md"
    page.parent.mkdir(parents=True)
    page.write_text("a", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "init")

    assert dates.upsert_git_span(tmp_path, "Notes/a.md") == ("2026-03-01", "2026-03-01")
    page.write_text("b", encoding="utf-8")
    today = datetime.date.today().isoformat()
    assert dates.upsert_git_span(tmp_path, "Notes/a.md") == ("2026-03-01", today)
