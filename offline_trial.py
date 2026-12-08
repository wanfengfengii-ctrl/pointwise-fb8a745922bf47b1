import argparse
import unittest

from workbench import Head, bad_frames, chunks, frame, rated_program, reference, small_program


class MeasuredHead:
    def __init__(self, profile):
        self._device = Head(profile)
        self.code = bytearray()
        self.emissions = []

    def step(self, byte):
        values = self._device.step(byte)
        self.code.append(byte)
        self.emissions.append(values)
        return values

    def export_state(self):
        return self._device.export_state()

    def restore_state(self, token):
        return self._device.restore_state(token)


class ColdRead:
    def __init__(self, card, profile):
        self.card = card
        self.profile = profile
        self.requested = 0
        self.heads = []

    def read(self, offset, count):
        if offset < 0 or count < 0 or offset + count > len(self.card):
            raise AssertionError("read outside the card")
        self.requested += count
        return self.card[offset:offset + count]

    def head_factory(self):
        head = MeasuredHead(self.profile)
        self.heads.append(head)
        return head

    def executed(self, code, samples):
        for head in self.heads:
            start = head.code.find(code)
            while start != -1:
                actual = tuple(
                    value for batch in head.emissions[start:start + len(code)] for value in batch
                )
                if actual == samples:
                    return True
                start = head.code.find(code, start + 1)
        return False

    def steps(self):
        return sum(len(head.code) for head in self.heads)


class OfflineInspection(unittest.TestCase):
    def check_card(self, card, program, profile, rated):
        from pressreplay import replay

        truth = reference(program, profile)
        self.assertIsInstance(card, bytes)
        if rated:
            self.assertLessEqual(len(card), 20 * 1024)
        for window in reversed(range(len(truth))):
            with self.subTest(window=window):
                cold = ColdRead(card, profile)
                actual = replay(cold.read, window, cold.head_factory)
                self.assertEqual(actual, truth[window])
                code = program[256 * window:256 * (window + 1)]
                self.assertTrue(cold.executed(code, truth[window][0]))
                if rated:
                    self.assertLessEqual(cold.requested, 1152)
                    self.assertLessEqual(cold.steps(), 800)
        for window in (-1, len(truth), 0.5):
            cold = ColdRead(card, profile)
            with self.assertRaises(ValueError):
                replay(cold.read, window, cold.head_factory)

    def test_reject_and_resume(self):
        from pressreplay import pack

        program = small_program()
        good = frame(program)
        for name, bad in bad_frames(good).items():
            with self.subTest(name=name):
                self.assertIsNone(pack(chunks(bad), lambda: Head(1)))
                card = pack(chunks(good), lambda: Head(1))
                self.check_card(card, program, 1, rated=False)

    def test_rated(self):
        from pressreplay import pack

        for seed in (9173, 9174, 9175):
            with self.subTest(seed=seed):
                program = rated_program(seed)
                profile = seed % 4
                card = pack(chunks(frame(program)), lambda: Head(profile))
                self.check_card(card, program, profile, rated=True)


def verify():
    suite = unittest.defaultTestLoader.loadTestsFromName("test_live")
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(OfflineInspection))
    return int(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())


def demo():
    from pressreplay import pack, replay

    program = small_program()
    good = frame(program)
    rejected = pack(chunks(bad_frames(good)["crc"]), lambda: Head(1))
    print("bad CRC:", rejected)
    card = pack(chunks(good), lambda: Head(1))
    if not isinstance(card, bytes):
        print("next reel:", card)
        return 1
    cold = ColdRead(card, 1)
    actual = replay(cold.read, 1, cold.head_factory)
    print("cold window 1:", actual)
    print("card, read, step bytes:", len(card), cold.requested, cold.steps())
    return int(rejected is not None or actual != ((-32768, 32767), 65535))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("verify", "demo"))
    args = parser.parse_args()
    raise SystemExit(verify() if args.action == "verify" else demo())
