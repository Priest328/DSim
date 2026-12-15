"""Shared exclusion with the live training batch; atomic, separate control files."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import psutil

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'Saved/ThesisFinalResults'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.pending')
    with temp.open('w', encoding='utf-8') as file:
        json.dump(data, file, indent=2, ensure_ascii=False)
        file.flush(); os.fsync(file.fileno())
    os.replace(temp, path)


def active_unreal():
    return [p.info for p in psutil.process_iter(['pid', 'name', 'cmdline'])
            if 'UnrealEditor' in (p.info['name'] or '') and
            str(ROOT).lower() in ' '.join(p.info['cmdline'] or []).lower()]


@contextmanager
def exclusive_experiment():
    import msvcrt
    path = ROOT / 'Saved/ThesisTrainingRecovery/batch.lock'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as file:
        file.seek(0, os.SEEK_END)
        if file.tell() == 0:
            file.write(b'0'); file.flush()
        file.seek(0)
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError('Active batch holds the experiment lock; no UE was launched') from exc
        try:
            if active_unreal():
                raise RuntimeError('An Unreal process is already active; no second process launched')
            yield
        finally:
            file.seek(0); msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
