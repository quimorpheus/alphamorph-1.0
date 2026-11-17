import unittest
from degenbrain import paper


class DrainedCurve(unittest.TestCase):
    def test_zero_reserves_never_divide(self):
        self.assertEqual(paper.curve_sell(10 ** 18, 0, 0), 0)
        self.assertEqual(paper.curve_buy(10 ** 18, 0, 5), 0)
        self.assertEqual(paper.depth_micro(10 ** 18, 0, 500), 0)
        self.assertEqual(paper.depth_micro(0, 0, 500), 0)
        self.assertGreater(paper.curve_sell(10 ** 18, 10 ** 18, 10 ** 17), 0)


if __name__ == "__main__":
    unittest.main()
