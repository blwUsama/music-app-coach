"""Input modes and the pitch range each one is tracked in.

A narrow range per mode is the cheapest octave-error defence there is: the
tracker cannot lock onto a pitch it isn't allowed to report. Humming and
singing share one voice range; whistling sits about two octaves higher.
"""

VOICE = "voice"
WHISTLE = "whistle"
AUTO = "auto"

RANGES_HZ = {
    VOICE: (65.0, 1050.0),  # C2 (low male hum) to C6 (high soprano)
    WHISTLE: (500.0, 4000.0),
}

# Names a request or manifest may use, and the range family each belongs to.
ALIASES = {"hum": VOICE, "sing": VOICE, "voice": VOICE, "whistle": WHISTLE, AUTO: AUTO}


def family(mode: str) -> str:
    try:
        return ALIASES[mode.lower()]
    except KeyError:
        raise ValueError(f"Unknown mode {mode!r}; use one of {sorted(ALIASES)}") from None
