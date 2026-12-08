import unittest

from pressreplay import inspect
from workbench import Head, bad_frames, chunks, frame, rated_program, reference, small_program


class LiveInspection(unittest.TestCase):
    def test_rejection_and_continuation(self):
        good = frame(small_program())
        for name, bad in bad_frames(good).items():
            with self.subTest(name=name):
                self.assertIsNone(inspect(chunks(bad), lambda: Head(1)))
                self.assertEqual(inspect(chunks(good), lambda: Head(1)), (
                    ((), None), ((-32768, 32767), 65535),
                ))

    def test_head_import_is_not_a_live_report(self):
        program = small_program()
        original = Head(1)
        for byte in program[:256]:
            original.step(byte)
        replacement = Head(1)
        self.assertTrue(replacement.restore_state(original.export_state()))
        actual = tuple(sample for byte in program[256:] for sample in replacement.step(byte))
        self.assertEqual(actual, (32767,))
        self.assertEqual(reference(program, 1)[1], ((-32768, 32767), 65535))

    def test_full_live_reel(self):
        for seed in (9173, 9174, 9175):
            with self.subTest(seed=seed):
                program = rated_program(seed)
                profile = seed % 4
                self.assertEqual(
                    inspect(chunks(frame(program)), lambda: Head(profile)),
                    reference(program, profile),
                )


if __name__ == "__main__":
    unittest.main()
