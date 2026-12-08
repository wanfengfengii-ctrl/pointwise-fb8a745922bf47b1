def run_live(program, head_factory):
    """Execute a verified program from reset and report successive windows."""
    head = head_factory()
    report = []
    for offset in range(0, len(program), 256):
        samples = tuple(
            sample for byte in program[offset:offset + 256] for sample in head.step(byte)
        )
        spread = max(samples) - min(samples) if samples else None
        report.append((samples, spread))
    return tuple(report)
