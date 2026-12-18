"""Convert a bounded portion of a reading to MP3 in an isolated process.
Django supplies text from an authorised course record. SSML is disabled.
"""

import re
import subprocess
import sys
from pathlib import Path


def segments(section):
    text = section["heading"] + ".\n\n" + section["text"]
    # Preserve words at segment boundaries whenever possible.
    pieces = []
    while len(text) > 1600:
        split = max(text.rfind(" ", 0, 1600), text.rfind("\n", 0, 1600))
        if split < 800:
            split = 1600
        pieces.append(text[:split])
        text = text[split:].lstrip()
    if text:
        pieces.append(text)
    return pieces


def generate(text):
    return subprocess.run(
        [sys.executable, str(Path(__file__).resolve())],
        input=text.encode("utf8"),
        env={"LANG": "C.UTF-8"},
        stdout=subprocess.PIPE,
        timeout=12,
        check=True,
    ).stdout


def synthesize(text):
    import ctypes as c

    import espeakng_loader
    import lameenc

    engine = espeakng_loader.load_library()
    engine.espeak_Initialize.argtypes = [c.c_int, c.c_int, c.c_char_p, c.c_int]
    engine.espeak_Initialize.restype = c.c_int
    path = str(Path(espeakng_loader.get_data_path()).parent).encode()
    rate = engine.espeak_Initialize(2, 0, path, 0)
    if rate <= 0 or engine.espeak_SetVoiceByName(b"en") != 0:
        raise RuntimeError("Voice could not initialise")
    engine.espeak_SetParameter(1, 155, 0)
    encoder = lameenc.Encoder()
    encoder.set_in_sample_rate(rate)
    encoder.set_channels(1)
    encoder.set_bit_rate(40)
    encoder.set_quality(5)
    result = bytearray()

    @c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_int, c.c_void_p)
    def receive(samples, count, events):
        if samples and count > 0:
            result.extend(encoder.encode(c.string_at(samples, 2 * count)))
        return 0

    engine.espeak_SetSynthCallback(receive)
    # Text mode, UTF-8 only. Disable markup and embedded control characters.
    text = (
        re.sub("[\\x00-\\x09\\x0b-\\x1f]", " ", text)
        .replace("₦", " naira ")
        .replace("[[", " ")
        .replace("]]", " ")
    )
    raw = text.encode("utf-8")
    engine.espeak_Synth.argtypes = [
        c.c_char_p,
        c.c_size_t,
        c.c_uint,
        c.c_int,
        c.c_uint,
        c.c_uint,
        c.c_void_p,
        c.c_void_p,
    ]
    if engine.espeak_Synth(raw, len(raw) + 1, 0, 1, 0, 1, None, None) != 0:
        raise RuntimeError("Speech conversion failed")
    result.extend(encoder.flush())
    return bytes(result)


if __name__ == "__main__":
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (384 * 1024 * 1024,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (9, 10))
    sys.stdout.buffer.write(synthesize(sys.stdin.buffer.read(7000).decode("utf-8")))
