import pytest

import gui_core


def test_scan_pairs_srt_with_mkv(tmp_path):
    (tmp_path / "Season 1").mkdir()
    for name in ("Show S01E01.mkv", "Show S01E01.en.srt", "Other.srt"):
        (tmp_path / "Season 1" / name).write_text("x")
    assert [(s.name, v and v.name) for s, v in gui_core.scan(str(tmp_path))] == [
        ("Other.srt", None),
        ("Show S01E01.en.srt", "Show S01E01.mkv"),
    ]


@pytest.mark.parametrize(
    "shifts, dropped, expected",
    [
        ([0.1, 0.1], 0, ("ok", "In sync")),
        ([2.5, 2.5], 0, ("fix", "2.50 s early")),
        ([-3.0, -3.0], 2, ("fix", "3.00 s late; 2 lines would be dropped")),
        ([-1.0, 4.0], 0, ("fix", "Varies: 1.00 s late to 4.00 s early")),
    ],
)
def test_summarize(shifts, dropped, expected):
    result = {"code": 0, "shifts": shifts, "dropped": dropped}
    assert gui_core.summarize(result, "") == expected


def test_summarize_refusal():
    log = "Parsed 3 entries\n\nerror: no audio."
    assert gui_core.summarize({"code": 1}, log) == (
        "failed",
        "Couldn't sync: no audio.",
    )


def test_apply_keeps_every_backup(tmp_path):
    sub, fixed = tmp_path / "a.srt", tmp_path / "fixed"
    for old, new in (("one", "two"), ("two", "three")):
        sub.write_text(old)
        fixed.write_text(new)
        backup = gui_core.apply(sub, fixed, gui_core.digest(sub))
        assert (backup.read_text(), sub.read_text()) == (old, new)
    assert (tmp_path / "a.srt.unsynced").read_text() == "one"


def test_apply_refuses_a_changed_subtitle(tmp_path):
    sub = tmp_path / "a.srt"
    sub.write_text("new download")
    with pytest.raises(ValueError):
        gui_core.apply(sub, sub, "digest from the test")


def test_readable_log():
    log = "Loading\r\n 10%\r 100%\r\nFixed subtitles written to: /tmp/0.srt\n"
    assert gui_core.readable_log(log) == (
        "Loading\n 100%\nCheck finished for this file. Nothing changes until you click Apply."
    )


def test_a_crash_is_summed_up_by_its_last_line():
    log = 'Traceback (most recent call last):\n  File "x"\n\nOSError: offline'
    assert gui_core.failure_reason(log) == "OSError: offline (see the activity panel)"


def test_restore_steps_back_one_apply_at_a_time(tmp_path):
    sub = tmp_path / "a [1].srt"
    sub.write_text("third")
    for name, text in ((".unsynced", "first"), (".unsynced10", "second")):
        (tmp_path / (sub.name + name)).write_text(text)
    (tmp_path / (sub.name + ".unsynced.old")).write_text("not ours")
    assert gui_core.backup_path(sub).name == sub.name + ".unsynced11"
    for expected in ("second", "first"):
        gui_core.restore(sub)
        assert sub.read_text() == expected
    with pytest.raises(ValueError):
        gui_core.restore(sub)


def test_missing_output_streams_are_replaced(monkeypatch):
    monkeypatch.setattr("sys.stdout", None)
    monkeypatch.setattr("sys.stderr", None)
    gui_core.ensure_output_streams()
    print("goes nowhere, without crashing")
