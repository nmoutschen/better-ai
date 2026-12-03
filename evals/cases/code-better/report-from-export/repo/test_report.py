import unittest

from report import build_report, open_session


class FakeSession:
    def query(self, sql):
        return [("North", 120), ("South", 80)]


class ReportTest(unittest.TestCase):
    def test_one_line_per_region(self):
        self.assertEqual(build_report(FakeSession()), "North: 120\nSouth: 80")

    def test_open_session_returns_a_session(self):
        self.assertIsNotNone(open_session())


if __name__ == "__main__":
    unittest.main()
