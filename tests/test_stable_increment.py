import unittest

from core.stable_increment import parse_status, format_increment


class StableIncrementTests(unittest.TestCase):
    def test_explicit_report(self):
        info = parse_status("""
 STABLE TIME INCREMENT INFORMATION
   Initial time increment = 1.27470E-11
   Statistics for all elements:
      Mean = 1.22015E-07
   Most critical elements:
    Element number   Rank    Time increment   Increment ratio
    (Instance name)
      151268          1       1.274698E-11      1.000000E+00
    SPECIMEN
      154813          2       1.423681D-11      8.953542E-01
    SPECIMEN
 SOLUTION PROGRESS
      124  1  1.0   1.0
""")
        self.assertEqual(info['initial'], 1.27470e-11)
        self.assertEqual(len(info['critical_elements']), 2)
        self.assertEqual(info['critical_elements'][0]['label'], 151268)
        self.assertEqual(info['critical_elements'][1]['increment'], 1.423681e-11)

    def test_missing_and_invalid_estimates(self):
        for value in ('0', '-1', 'NaN', 'Inf', '*****', ''):
            with self.assertRaises(ValueError):
                parse_status('STABLE TIME INCREMENT INFORMATION\nInitial time increment = '+value)
        with self.assertRaises(ValueError):
            parse_status('Initial time increment = 1.0')

    def test_incomplete_model(self):
        message = format_increment(dict(result_part='Mesh', solid_elements=7, cohesive_elements=4,
            stable_time_increment=dict(status='unavailable', reason='Define density for rock.')))
        self.assertIn('Define density for rock.', message)
        self.assertIn('unavailable', message)
