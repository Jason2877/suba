"""What the GUI does, without the window: pair files, test a sync, apply it."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

import main

APP_VERSION = "1.0.6"
IN_SYNC = 0.2  # s: closer than this is left alone


def app_folder() -> Path:
    frozen = getattr(sys, "frozen", False)
    return Path(sys.executable if frozen else __file__).resolve().parent


def add_app_folder_to_path() -> None:
    """So ffmpeg.exe and ffprobe.exe can simply sit next to Suba.exe."""
    os.environ["PATH"] = str(app_folder()) + os.pathsep + os.environ.get("PATH", "")


def ensure_output_streams() -> None:
    """A windowed exe, and the processes it starts, have no stdout or stderr.

    Anything that prints there, such as a decoding process reporting an error,
    would then crash on top of it.
    """
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def missing_tools() -> list[str]:
    return [t for t in ("ffmpeg", "ffprobe") if shutil.which(t) is None]


def scan(folder: str) -> list[tuple[Path, Path | None]]:
    """Every .srt under `folder`, with the .mkv it belongs to, or None."""
    root = Path(folder)
    owners = {
        sub: video
        for sub, video in main.find_pairs(root)
        if video.suffix.lower() == ".mkv"
    }
    subs = sorted(
        p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".srt"
    )
    return [(sub, owners.get(sub)) for sub in subs]


def digest(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --------------------------------------------------------------------------- #
# The worker: one run of suba, in its own process
# --------------------------------------------------------------------------- #


def _hide_consoles() -> None:
    """A windowed program's ffmpegs would each flash up a console window."""
    if os.name != "nt":
        return
    original = subprocess.Popen.__init__

    def quiet(self, *args, **kwargs):
        kwargs["creationflags"] = (
            kwargs.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
        )
        original(self, *args, **kwargs)

    subprocess.Popen.__init__ = quiet


def run_worker(job_path: str) -> int:
    """Sync one subtitle to a temporary file and note what would change."""
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    # A windowed exe has no stdout: everything suba says goes to the log.
    log = open(job["log"], "w", encoding="utf-8", errors="replace", buffering=1)
    sys.stdout = sys.stderr = log
    _hide_consoles()

    parse, write = main.parse_subtitle, main.write_subtitle
    seen = {}

    def parse_and_remember(path):
        entries = parse(path)
        for e in entries:
            e["orig_start"] = e["start"]
        seen["total"] = sum(1 for e in entries if e["text"] or e.get("raw"))
        return entries

    def write_and_measure(path, entries):
        written = [e for e in entries if e["text"]]
        seen["shifts"] = [e["start"] - e["orig_start"] for e in written]
        seen["dropped"] = max(0, seen.get("total", 0) - len(written))
        write(path, entries)

    main.parse_subtitle, main.write_subtitle = parse_and_remember, write_and_measure
    sys.argv = ["suba", job["subtitle"], job["video"], "-o", job["output"]]
    code = 0
    try:
        main.main()
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code)
        code = e.code if isinstance(e.code, int) else int(e.code is not None)
    except Exception:
        traceback.print_exc()
        code = 1
    result = {
        "code": code,
        "shifts": seen.get("shifts"),
        "dropped": seen.get("dropped", 0),
    }
    Path(job["result"]).write_text(json.dumps(result), encoding="utf-8")
    log.flush()
    return code


# --------------------------------------------------------------------------- #
# Reading the result
# --------------------------------------------------------------------------- #


def describe_shift(shift: float) -> str:
    """`shift` is what has to be added to a subtitle time to put it right."""
    if abs(shift) < IN_SYNC:
        return "on time"
    return f"{abs(shift):.2f} s {'early' if shift > 0 else 'late'}"


def readable_log(log: str) -> str:
    """A worker's log as shown in the window."""
    lines = []
    for line in log.replace("\r\n", "\n").split("\n"):
        line = line.rstrip("\r").split("\r")[-1]  # a progress bar redraws itself
        if line.startswith("Fixed subtitles written to:"):  # a temporary file
            line = (
                "Check finished for this file. Nothing changes until you click Apply."
            )
        lines.append(line)
    return "\n".join(lines).strip()


def failure_reason(log: str) -> str:
    """Suba explains a refusal in its last paragraph."""
    if "Traceback (most recent call last)" in log:  # a crash: its last line says why
        return log.strip().splitlines()[-1] + " (see the activity panel)"
    paragraphs = [p for p in log.strip().split("\n\n") if p.strip()]
    if not paragraphs:
        return "no explanation was given"
    text = " ".join(paragraphs[-1].split())
    return text.removeprefix("error: ")


def summarize(result: dict | None, log: str) -> tuple[str, str]:
    """(state, text): state is 'fix', 'ok' or 'failed'."""
    shifts = (result or {}).get("shifts")
    if not result or result["code"] != 0 or not shifts:
        return "failed", "Couldn't sync: " + failure_reason(log)
    low, high, dropped = min(shifts), max(shifts), result["dropped"]
    if max(abs(low), abs(high)) < IN_SYNC and not dropped:
        return "ok", "In sync"
    if high - low < IN_SYNC:
        text = describe_shift((low + high) / 2).capitalize()
    else:
        causes = []
        cuts = log.count("cut found at")
        if cuts:
            causes.append(f"{cuts} cut{'s' if cuts > 1 else ''}")
        if "frame-rate conversion detected" in log or "Frame rate:" in log:
            causes.append("speed difference")
        if "uneven timing" in log:
            causes.append("uneven timing")
        text = f"Varies: {describe_shift(low)} to {describe_shift(high)}"
        if causes:
            text += f" ({', '.join(causes)})"
    if dropped:
        text += f"; {dropped} line{'s' if dropped > 1 else ''} would be dropped"
    return "fix", text


# --------------------------------------------------------------------------- #
# Applying
# --------------------------------------------------------------------------- #


def backups(sub: Path) -> list[Path]:
    """The backups of `sub`, oldest first: 'name.srt.unsynced', '...unsynced2'."""
    stem = sub.name + main.BACKUP_SUFFIX
    found = []
    for path in sub.parent.iterdir():
        number = path.name[len(stem) :] if path.name.startswith(stem) else None
        if number == "" or (number or "").isdecimal():
            found.append((int(number or 1), path))
    return [path for _, path in sorted(found)]


def backup_path(sub: Path) -> Path:
    """The next backup name after the newest: one is never overwritten."""
    older = backups(sub)
    if not older:
        return sub.with_name(sub.name + main.BACKUP_SUFFIX)
    last = older[-1].name[len(sub.name + main.BACKUP_SUFFIX) :]
    return sub.with_name(f"{sub.name}{main.BACKUP_SUFFIX}{int(last or 1) + 1}")


def restore(sub: Path) -> Path:
    """Undo the last Apply: the newest backup goes back over `sub`."""
    older = backups(sub)
    if not older:
        raise ValueError("there is no backup to restore")
    os.replace(older[-1], sub)
    return older[-1]


def show_in_folder(path: Path) -> None:
    """Open the file manager, with the file highlighted where it can be."""
    if os.name == "nt":
        subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
    else:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, str(path.parent)])


def apply(sub: Path, fixed: Path, tested_digest: str) -> Path:
    """Put the tested result in place of `sub`; returns where the original went."""
    if digest(sub) != tested_digest:
        raise ValueError("the subtitle changed since the check; check it again")
    backup = backup_path(sub)
    shutil.copy2(sub, backup)
    staged = sub.with_name(sub.name + ".suba-tmp")
    try:
        shutil.copyfile(fixed, staged)
        os.replace(staged, sub)
    finally:
        staged.unlink(missing_ok=True)
    return backup
