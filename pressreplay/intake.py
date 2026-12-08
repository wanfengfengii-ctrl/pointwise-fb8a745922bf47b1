from struct import unpack_from
from zlib import crc32

from .reader import run_live

_WINDOW_SIZE = 256
_MAX_SIZE = 6 + 64 * _WINDOW_SIZE + 4


def verified_program(chunks):
    frame = bytearray()
    for chunk in chunks:
        if len(frame) + len(chunk) > _MAX_SIZE:
            return None
        frame.extend(chunk)
    if len(frame) < 10 or frame[:4] != b"PR01":
        return None
    count = unpack_from("<H", frame, 4)[0]
    if not 1 <= count <= 64 or len(frame) != 10 + count * _WINDOW_SIZE:
        return None
    if crc32(memoryview(frame)[:-4]) != unpack_from("<I", frame, len(frame) - 4)[0]:
        return None
    return bytes(frame[6:-4])


def inspect(chunks, head_factory):
    """Verify one source reel and return the full live report, or None."""
    program = verified_program(chunks)
    if program is None:
        return None
    return run_live(program, head_factory)
