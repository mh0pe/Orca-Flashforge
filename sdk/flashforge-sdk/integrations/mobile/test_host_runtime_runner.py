"""Receipt-parser regressions; no emulator or application execution is implied."""
import unittest

import run_host_runtime as runner


def result(method=runner.TEST_METHOD, code=0):
    return (f"INSTRUMENTATION_STATUS: class={runner.TEST_CLASS}\n"
            f"INSTRUMENTATION_STATUS: test={method}\n"
            f"INSTRUMENTATION_STATUS_CODE: {code}\n"
            "INSTRUMENTATION_RESULT: stream=\nOK (1 test)\nINSTRUMENTATION_CODE: -1\n")


class HostRuntimeRunnerTests(unittest.TestCase):
    def test_selected_method_requires_a_completed_pass(self):
        self.assertEqual(runner.inspect_instrumentation(result(), 0)["method"], runner.TEST_METHOD)

    def test_an_unrelated_passing_method_does_not_qualify_the_host(self):
        with self.assertRaises(ValueError):
            runner.inspect_instrumentation(result("anotherCase"), 0)

    def test_ignored_failed_and_nonzero_process_results_are_rejected(self):
        for code in (-4, -3, -2, -1, 1):
            with self.subTest(code=code), self.assertRaises(ValueError):
                runner.inspect_instrumentation(result(code=code), 0)
        with self.assertRaises(ValueError):
            runner.inspect_instrumentation(result(), 1)

    def test_summary_only_and_duplicate_results_do_not_pass(self):
        with self.assertRaises(ValueError):
            runner.inspect_instrumentation("OK (1 test)\nINSTRUMENTATION_CODE: -1\n", 0)
        with self.assertRaises(ValueError):
            runner.inspect_instrumentation(result() + result(), 0)


if __name__ == "__main__":
    unittest.main()
