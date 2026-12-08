import argparse
from hashlib import shake_256
from random import Random
from struct import pack, unpack
from zlib import crc32


class Head:
    def __init__(self, profile):
        self._profile = profile
        self._zero = shake_256(bytes([profile])).digest(128)
        self._state = self._zero
        self._pending = None

    def export_state(self):
        return self._state

    def restore_state(self, token):
        if not isinstance(token, bytes) or len(token) != 128:
            return False
        self._state = token
        self._pending = None
        return True

    def step(self, byte):
        if byte == 252:
            self._state = self._zero
            self._pending = None
        elif byte == 253:
            self._pending = unpack("<h", self._state[:2])[0]
        elif byte == 254:
            sample = self._pending
            self._pending = None
            return () if sample is None else (sample,)
        elif byte == 255:
            return unpack("<h", self._state[:2])
        elif byte == 251:
            self._pending = -32768
        elif byte == 250:
            return (32767,)
        elif byte % 4 == self._profile:
            self._state = shake_256(self._state + bytes([byte])).digest(128)
        return ()


def small_program():
    return bytes(255) + bytes([251, 254, 250]) + bytes(254)


def rated_program(seed):
    rng = Random(seed)
    profile = seed % 4
    active = [byte for byte in range(250) if byte % 4 == profile]
    quiet = [byte for byte in range(250) if byte % 4 != profile]
    program = bytearray()
    for _ in range(64):
        window = rng.choices(active, k=64) + rng.choices(quiet, k=192)
        rng.shuffle(window)
        program.extend(window)
    spans = [2] * 8 + [3] * 16
    rng.shuffle(spans)
    start = 0
    for span in spans:
        program[256 * start + rng.randrange(45, 125)] = 253
        program[256 * (start + span - 1) + rng.randrange(20, 105)] = 254
        start += span
    for start in range(0, 64, 6):
        program[256 * start] = 252
    for window in range(64):
        program[256 * window + 230] = 255
    return bytes(program)


def frame(program):
    body = b"PR01" + pack("<H", len(program) // 256) + program
    return body + pack("<I", crc32(body))


def chunks(data):
    pos = 0
    widths = (1, 2, 1, 1, 3, 257, 4096, 5, 1019)
    while pos < len(data):
        for width in widths:
            if pos >= len(data):
                break
            yield data[pos:pos + width]
            pos += width


def bad_frames(good):
    return {
        "magic": b"QR01" + good[4:],
        "count-zero": frame(b""),
        "count-large": b"PR01" + pack("<H", 65) + good[6:],
        "length": good[:6 + 255],
        "tail-short": good[:-1],
        "crc": good[:-1] + bytes([good[-1] ^ 1]),
        "trailing": good + b"\x00",
    }


def reference(program, profile):
    head = Head(profile)
    by_window = []
    for start in range(0, len(program), 256):
        values = []
        for byte in program[start:start + 256]:
            values.extend(head.step(byte))
        spread = max(values) - min(values) if values else None
        by_window.append((tuple(values), spread))
    return tuple(by_window)


def demo_live():
    from pressreplay import inspect

    good = frame(small_program())
    bad = bad_frames(good)["crc"]
    rejected = inspect(chunks(bad), lambda: Head(1))
    accepted = inspect(chunks(good), lambda: Head(1))
    print("rejected:", rejected)
    print("live windows:", accepted)
    return int(rejected is not None or accepted != (((), None), ((-32768, 32767), 65535)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("demo-live",))
    parser.parse_args()
    raise SystemExit(demo_live())
