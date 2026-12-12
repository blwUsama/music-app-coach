"""Offline check: render a seed song, transcribe it, compare pitches.

  .venv/Scripts/python tools/smoke_test.py [song.mid]
Needs the service running on http://127.0.0.1:5090 (or set TRANSCRIBER_URL).
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

import pretty_midi

ROOT = Path(__file__).resolve().parents[1]
song = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "songs" / "ode-to-joy.mid"

with tempfile.TemporaryDirectory() as folder:
    wav = Path(folder) / "take.wav"
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_take.py"), str(song), str(wav), "--start", "1"], check=True)

    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"take.wav\"\r\n"
            "Content-Type: audio/wav\r\n\r\n").encode() + wav.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(os.environ.get("TRANSCRIBER_URL", "http://127.0.0.1:5090") + "/transcribe", body,
                                     {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    started = time.perf_counter()
    result = json.load(urllib.request.urlopen(request))
    elapsed = time.perf_counter() - started

expected = [n.pitch for n in sorted(pretty_midi.PrettyMIDI(str(song)).instruments[0].notes, key=lambda n: n.start)]
heard = [n["pitch"] for n in result["played"]]
same = sum(a == b for a, b in zip(expected, heard))
print(f"{song.name}: expected {len(expected)} notes, heard {len(heard)}, "
      f"{same} pitches line up one-to-one, {elapsed:.1f} s")
print("expected:", expected)
print("heard:   ", heard)
sys.exit(0 if len(heard) == len(expected) and same == len(expected) else 1)
