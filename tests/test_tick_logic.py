"""Tests for the pure helpers of the 60 ms tick in earbear.py.

earbear.py cannot be imported on a machine without Windows, numpy and Tk, so the helpers are taken out of the
source with ast and run on their own (they only need `math` and the two WIND_* constants).

Run from the repository root:  python -I -m unittest discover -s tests -v
"""
import ast
import math
import pathlib
import unittest

SRC = (pathlib.Path(__file__).resolve().parent.parent / 'earbear.py').read_text(encoding='utf-8')
HELPERS = ('wind_gain', 'tape_step', 'glide_levels', 'wave_mod', 'dips_mod')


def load():
    tree = ast.parse(SRC)
    ns = {'math': math}
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Tuple) and [e.id for e in t.elts] == ['WIND_PART', 'WIND_MIN']
                                                for t in node.targets):
            exec(compile(ast.Module([node], []), 'earbear.py', 'exec'), ns)
        if isinstance(node, ast.FunctionDef) and node.name in HELPERS:
            exec(compile(ast.Module([node], []), 'earbear.py', 'exec'), ns)
    return ns


NS = load()
wind_gain, tape_step, glide_levels, wave_mod, dips_mod = (NS[n] for n in HELPERS)
WIND_PART, WIND_MIN = NS['WIND_PART'], NS['WIND_MIN']


class WindGain(unittest.TestCase):
    def test_off_or_no_timer_or_short_timer_is_unity(self):
        self.assertEqual(wind_gain(0, 7200, 7200, False), 1.0)
        self.assertEqual(wind_gain(0, None, 7200, True), 1.0)
        self.assertEqual(wind_gain(0, WIND_MIN, WIND_MIN, True), 1.0)       # not longer than the minimum

    def test_full_level_before_the_last_part(self):
        self.assertEqual(wind_gain(0, 7200, 7200, True), 1.0)

    def test_falls_to_zero_at_the_end(self):
        self.assertEqual(wind_gain(7200, 7200, 7200, True), 0.0)
        self.assertEqual(wind_gain(9000, 7200, 7200, True), 0.0)            # past the end: clamped, never negative

    def test_halfway_through_the_last_part_is_a_quarter(self):
        now = 7200 - WIND_PART * 7200 / 2
        self.assertAlmostEqual(wind_gain(now, 7200, 7200, True), 0.25)

    def test_never_rises_while_time_passes(self):
        vals = [wind_gain(t, 7200, 7200, True) for t in range(0, 7201, 60)]
        self.assertTrue(all(b <= a + 1e-12 for a, b in zip(vals, vals[1:])))


class TapeStep(unittest.TestCase):
    def test_slower_and_faster_move_by_the_rate_and_clamp(self):
        self.assertAlmostEqual(tape_step('slower', 0.0, 1.0, 0, 0), -0.02)
        self.assertAlmostEqual(tape_step('faster', 0.0, 1.0, 0, 0), 0.02)
        self.assertEqual(tape_step('slower', -1.0, 5.0, 0, 0), -1.0)
        self.assertEqual(tape_step('faster', 1.0, 5.0, 0, 0), 1.0)

    def test_alt_is_a_sine_of_period_one_minute_and_amplitude_08(self):
        self.assertAlmostEqual(tape_step('alt', 0.3, 0.1, 100, 100), 0.0)
        self.assertAlmostEqual(tape_step('alt', 0.3, 0.1, 115, 100), 0.8)
        self.assertAlmostEqual(tape_step('alt', 0.3, 0.1, 145, 100), -0.8)
        self.assertAlmostEqual(tape_step('alt', 0.3, 0.1, 160, 100), 0.0, places=9)

    def test_other_modes_leave_it_alone(self):
        self.assertEqual(tape_step('', 0.37, 1.0, 5, 0), 0.37)
        self.assertEqual(tape_step(None, -0.5, 1.0, 5, 0), -0.5)


class GlideLevels(unittest.TestCase):
    G = dict(t0=10.0, dur=4.0, old=[-60.0, -30.0, 0.0], new=[0.0, -30.0, -60.0])

    def test_start_middle_end(self):
        db, u = glide_levels(self.G, 10.0)
        self.assertEqual((db, u), (self.G['old'], 0.0))
        db, u = glide_levels(self.G, 12.0)
        self.assertEqual(u, 0.5)
        self.assertEqual(db, [-30.0, -30.0, -30.0])                         # smoothstep(0.5) = 0.5
        db, u = glide_levels(self.G, 14.0)
        self.assertEqual((db, u), (self.G['new'], 1.0))

    def test_after_the_end_stays_at_the_target(self):
        db, u = glide_levels(self.G, 99.0)
        self.assertEqual((db, u), (self.G['new'], 1.0))

    def test_smoothstep_is_slow_at_the_ends(self):
        _, u1 = glide_levels(self.G, 10.4)
        db1, _ = glide_levels(self.G, 10.4)
        self.assertAlmostEqual(db1[0], -60.0 + 60.0 * (u1 * u1 * (3 - 2 * u1)))
        self.assertLess(db1[0] + 60.0, 60.0 * u1)                           # behind the straight line near the start


class WaveMod(unittest.TestCase):
    def test_ten_bands_bounded_by_depth(self):
        m = wave_mod(3.0, 0.0, 1.0, 12.0)
        self.assertEqual(len(m), 10)
        self.assertTrue(all(0.0 <= v <= 12.0 for v in m))

    def test_peak_sits_on_the_centre_at_start_and_sweeps(self):
        m = wave_mod(0.0, 0.0, 1.0, 10.0)                                   # sin(0) = 0 -> p = 4.5
        self.assertAlmostEqual(m[4], m[5])
        self.assertEqual(max(range(10), key=lambda i: m[i]) in (4, 5), True)
        m = wave_mod(10.0, 0.0, 1.0, 10.0)                                  # quarter period at speed 1 -> p = 9
        self.assertEqual(max(range(10), key=lambda i: m[i]), 9)

    def test_zero_depth_is_silent(self):
        self.assertEqual(wave_mod(5.0, 0.0, 2.0, 0.0), [0.0] * 10)


class DipsMod(unittest.TestCase):
    def test_no_dips(self):
        self.assertEqual(dips_mod(5.0, []), ([0.0] * 10, []))

    def test_dip_peaks_in_the_middle_and_expires(self):
        dips = [(2, 10.0, 4.0, 0.5)]
        mod, keep = dips_mod(10.0, dips)
        self.assertEqual((mod[2], keep), (0.0, dips))
        mod, keep = dips_mod(12.0, dips)
        self.assertAlmostEqual(mod[2], 0.5)
        self.assertEqual(keep, dips)
        mod, keep = dips_mod(14.0, dips)                                    # u == 1: finished and dropped
        self.assertEqual((mod, keep), ([0.0] * 10, []))

    def test_overlapping_dips_on_one_band_add_up(self):
        dips = [(1, 10.0, 4.0, 0.25), (1, 10.0, 4.0, 0.25)]
        mod, _ = dips_mod(12.0, dips)
        self.assertAlmostEqual(mod[1], 0.5)

    def test_input_list_is_not_modified(self):
        dips = [(0, 0.0, 2.0, 1.0), (1, 5.0, 2.0, 1.0)]
        before = list(dips)
        dips_mod(3.0, dips)
        self.assertEqual(dips, before)


if __name__ == '__main__':
    unittest.main()
