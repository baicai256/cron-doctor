import unittest

from cron_doctor import cron


class ParseTests(unittest.TestCase):
    def test_valid_expressions(self):
        for expr in ["0 21 * * *", "*/5 * * * *", "0 0 1 * 1", "30 1-5 * * 1,3,5"]:
            with self.subTest(expr=expr):
                cron.parse(expr)

    def test_wrong_field_count(self):
        with self.assertRaises(cron.CronError):
            cron.parse("0 21 * *")

    def test_out_of_range(self):
        with self.assertRaises(cron.CronError):
            cron.parse("60 21 * * *")
        with self.assertRaises(cron.CronError):
            cron.parse("0 24 * * *")

    def test_bad_token(self):
        with self.assertRaises(cron.CronError):
            cron.parse("0 21 * * abc")

    def test_range_out_of_bounds(self):
        with self.assertRaises(cron.CronError):
            cron.parse("0 0-30 * * *")


class IntervalTests(unittest.TestCase):
    def test_star_slash(self):
        self.assertEqual(cron.min_interval_minutes(cron.parse("*/15 * * * *")), 15)

    def test_fixed_minute_every_hour(self):
        self.assertEqual(cron.min_interval_minutes(cron.parse("7 * * * *")), 60)

    def test_unknown_is_none(self):
        self.assertIsNone(cron.min_interval_minutes(cron.parse("0 21 * * *")))

    def test_step_with_hour_window(self):
        self.assertEqual(cron.min_interval_minutes(cron.parse("*/5 0-1 * * *")), 5)


if __name__ == "__main__":
    unittest.main()
