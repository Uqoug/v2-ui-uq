import unittest

from util.cmd_util import exec_cmd


class CommandUtilityTests(unittest.TestCase):
    def test_captures_stdout_and_exit_code(self):
        output, code = exec_cmd("printf 'hello'")
        self.assertEqual(output, 'hello')
        self.assertEqual(code, 0)

    def test_preserves_nonzero_exit_code(self):
        output, code = exec_cmd("printf 'failed'; exit 7")
        self.assertEqual(output, 'failed')
        self.assertEqual(code, 7)

    def test_timeout_kills_process_and_returns(self):
        output, code = exec_cmd("sleep 2", timeout=0.1)
        self.assertEqual(code, -1)


if __name__ == '__main__':
    unittest.main()
