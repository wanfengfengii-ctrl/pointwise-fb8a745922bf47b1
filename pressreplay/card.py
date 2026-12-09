"""Offline replay card: packing verified source reels and cold window replay.

Card format (all integers little-endian), built and read only through the
public head interface (step / export_state / restore_state):

    magic      4 bytes  b"PRC1"
    count      u16      number of instruction windows (1..64)
    program    count * 256 bytes, verbatim source instruction windows
    index      count * 2 bytes, u16 checkpoint index per window;
               0xFFFF means the window cold-starts from program byte zero
    checkpoint table, one record per checkpoint in ascending window order:
        position u16   window index whose boundary holds the exported state
        token    128B  head.export_state() at that boundary
    checksum   u32      CRC32 (zlib.crc32) over every preceding byte

Two rules make a single checkpoint sufficient for correct cold replay:

* A checkpoint is only stored at a boundary where no sample is pending,
  because restore_state drops the device's pending slot. Pending status is
  derived solely from the public opcodes (253/251 arm, 252/254 disarm); all
  device state itself goes through the head interface.
* Replay re-executes the preparation windows to rebuild device state, but
  discards every sample they emit: the emitting opcodes never mutate device
  state (255/250 only read state; 254 only clears the pending slot), so the
  state at the target window matches a faithful run. Only the target
  window's own emissions are reported.

Each window's checkpoint is the newest disarmed boundary at most two
windows earlier, so preparation plus the target window never exceeds 768
step bytes; one cold window requests at most 993 card bytes.
"""

from struct import pack as _pack, unpack_from
from zlib import crc32

from .intake import verified_program

_MAGIC = b"PRC1"
_WINDOW_SIZE = 256
_STATE_SIZE = 128
_NO_CHECKPOINT = 0xFFFF
_MAX_PREP_WINDOWS = 2
_HEADER_SIZE = 6
_RECORD_SIZE = 2 + _STATE_SIZE


def _is_pending_opcode(byte):
    return byte == 253 or byte == 251


def _is_disarm_opcode(byte):
    return byte == 252 or byte == 254


def _boundary_pending(program, count):
    """armed[w] is True when a sample awaits emission at boundary w."""
    pending = False
    armed = [False]
    for window in range(count):
        for byte in program[window * _WINDOW_SIZE:(window + 1) * _WINDOW_SIZE]:
            if _is_pending_opcode(byte):
                pending = True
            elif _is_disarm_opcode(byte):
                pending = False
        armed.append(pending)
    return armed


def pack(chunks, head_factory):
    """Verify a source reel and return its offline card bytes, else None."""
    program = verified_program(chunks)
    if program is None:
        return None

    count = len(program) // _WINDOW_SIZE
    armed = _boundary_pending(program, count)

    # Newest disarmed boundary within the preparation budget. Boundary 0 is
    # the factory reset and needs no stored token.
    checkpoint_windows = []
    checkpoint_index = {}
    entries = []
    for window in range(count):
        low = max(0, window - _MAX_PREP_WINDOWS)
        chosen = next(
            (candidate for candidate in range(window, low - 1, -1)
             if not armed[candidate]),
            None,
        )
        if chosen is None:
            return None
        if chosen == 0:
            entries.append(_NO_CHECKPOINT)
            continue
        if chosen not in checkpoint_index:
            checkpoint_index[chosen] = len(checkpoint_windows)
            checkpoint_windows.append(chosen)
        entries.append(checkpoint_index[chosen])

    # Drive the real head once from reset, exporting only chosen boundaries.
    head = head_factory()
    wanted = set(checkpoint_windows)
    tokens = {}
    for window in range(count):
        if window in wanted:
            tokens[window] = head.export_state()
        for byte in program[window * _WINDOW_SIZE:(window + 1) * _WINDOW_SIZE]:
            head.step(byte)

    header = _MAGIC + _pack("<H", count)
    index = b"".join(_pack("<H", entry) for entry in entries)
    table = b"".join(
        _pack("<H", window) + tokens[window] for window in checkpoint_windows
    )
    body = header + program + index + table
    return body + _pack("<I", crc32(body))


def replay(read, window, head_factory):
    """Cold-replay one source window from the card behind read()."""
    if isinstance(window, bool) or not isinstance(window, int):
        raise ValueError("window must be an integer index")
    header = read(0, _HEADER_SIZE)
    if len(header) != _HEADER_SIZE or bytes(header[:4]) != _MAGIC:
        raise ValueError("invalid replay card")
    count = unpack_from("<H", header, 4)[0]
    if not 1 <= count <= 64 or not 0 <= window < count:
        raise ValueError("window out of range")

    index_base = _HEADER_SIZE + count * _WINDOW_SIZE
    raw_entry = read(index_base + 2 * window, 2)
    if len(raw_entry) != 2:
        raise ValueError("truncated replay card")
    entry = unpack_from("<H", raw_entry, 0)[0]

    head = head_factory()
    if entry == _NO_CHECKPOINT:
        start_window = 0
    else:
        # The checkpoint table sits between the index and the trailing CRC.
        table_base = index_base + 2 * count
        record = read(table_base + _RECORD_SIZE * entry, _RECORD_SIZE)
        if len(record) != _RECORD_SIZE:
            raise ValueError("invalid replay card")
        start_window = unpack_from("<H", record, 0)[0]
        if not 0 < start_window <= window:
            raise ValueError("invalid replay card")
        if not head.restore_state(bytes(record[2:])):
            raise ValueError("invalid replay card")

    start = start_window * _WINDOW_SIZE
    target = _WINDOW_SIZE * (window + 1)
    segment = read(_HEADER_SIZE + start, target - start)
    if len(segment) != target - start:
        raise ValueError("truncated replay card")

    target_start = _WINDOW_SIZE * window
    samples = []
    for pos in range(start, target):
        emitted = head.step(segment[pos - start])
        # Preparation windows rebuild head state; their emissions belong to
        # earlier windows and are not part of this window's report.
        if pos >= target_start:
            samples.extend(emitted)

    samples = tuple(samples)
    spread = max(samples) - min(samples) if samples else None
    return samples, spread
