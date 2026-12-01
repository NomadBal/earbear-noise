"""Tests for the audio engine of earbear.py: the loudness rules that must never break.

Part 1 needs only the standard library (the two pure helpers are taken out of the source with ast).
Part 2 runs the real Engine and needs numpy and tkinter importable; it is skipped otherwise. It does not touch the sound
card: blocks are produced with Engine.produce_step() and read from the queue.

Run from the repository root:  python -I -m unittest discover -s tests -v
"""
import ast
import math
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / 'earbear.py').read_text(encoding='utf-8')


def load_pure():
    ns = {'math': math}
    for node in ast.parse(SRC).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Tuple) and [e.id for e in t.elts] == ['WARN', 'START_CAP']
                                                for t in node.targets):
            exec(compile(ast.Module([node], []), 'earbear.py', 'exec'), ns)
        if isinstance(node, ast.FunctionDef) and node.name in ('level_slew', 'duck_step'):
            exec(compile(ast.Module([node], []), 'earbear.py', 'exec'), ns)
    return ns


PURE = load_pure()
level_slew, duck_step, WARN, START_CAP = PURE['level_slew'], PURE['duck_step'], PURE['WARN'], PURE['START_CAP']


class LevelSlew(unittest.TestCase):
    def test_rises_are_gradual_and_slower_when_slow(self):
        self.assertEqual(level_slew(True, True, True, True, 0.5), 0.05)
        self.assertEqual(level_slew(True, False, False, True, 0.5), 0.15)
        self.assertLess(level_slew(True, True, True, True, 0.5), level_slew(True, False, False, True, 0.5))

    def test_falls_are_faster_than_slow_rises(self):
        self.assertEqual(level_slew(True, True, True, False, 0.5), 0.12)
        self.assertGreater(level_slew(True, True, True, False, 0.5), level_slew(True, True, True, True, 0.5))

    def test_above_the_protection_threshold_every_rise_takes_about_six_seconds(self):
        for slow in (True, False):
            self.assertEqual(level_slew(True, True, slow, True, WARN + 0.01), 0.0164)
        self.assertEqual(level_slew(True, True, True, True, WARN), 0.05)           # the threshold itself is not above it
        self.assertEqual(level_slew(True, True, True, False, 1.0), 0.12)            # falls are not slowed down

    def test_the_protected_rise_is_never_faster_than_any_other_rise(self):
        protected = level_slew(True, False, False, True, 1.0)
        self.assertTrue(all(protected <= level_slew(True, f, s, True, 0.5) for f in (True, False) for s in (True, False)))

    def test_paused_fades_out(self):
        self.assertEqual(level_slew(False, True, True, False, 1.0), 0.06)
        self.assertEqual(level_slew(False, False, False, False, 1.0), 0.3)

    def test_launch_cap_is_below_the_warning_threshold(self):
        self.assertLess(START_CAP, WARN)


class DuckStep(unittest.TestCase):
    def test_nothing_to_duck_stays_at_full_level(self):
        self.assertEqual(duck_step(1.0, False, False), 1.0)

    def test_chime_or_other_sound_goes_towards_half(self):
        self.assertAlmostEqual(duck_step(1.0, True, False), 1.0 + (0.5 - 1.0) * 0.5)
        self.assertAlmostEqual(duck_step(1.0, False, True), 1.0 + (0.5 - 1.0) * 0.15)

    def test_chime_ducks_faster_than_other_sound_and_both_converge(self):
        self.assertLess(duck_step(1.0, True, False), duck_step(1.0, False, True))
        g = 1.0
        for _ in range(200):
            g = duck_step(g, False, True)
        self.assertAlmostEqual(g, 0.5, places=3)

    def test_recovery_is_gentle(self):
        self.assertAlmostEqual(duck_step(0.5, False, False), 0.5 + 0.5 * 0.1)


try:
    sys.path.insert(0, str(ROOT))
    import numpy as np
    import earbear as E
    HAVE_ENGINE = True
except Exception:                                                              # no numpy, no Tk or not importable here
    HAVE_ENGINE = False

FS = 48000
BLK = 2048 / FS if HAVE_ENGINE else 0.0


def make_engine(vol, playing=True, preset='Pink', cur=None):
    e = E.Engine(FS)
    e.rng = np.random.default_rng(7)
    e.target[:] = np.array(E.dbv(E.PRESETS[preset]), dtype=float)
    e.cur[:] = e.target if cur is None else cur
    e.vol, e.playing = vol, playing
    return e


def blocks(e, n):
    out = []
    for _ in range(n):
        e.produce_step()
        if e.fifo:
            out.append(e.fifo.popleft())
    return out


def rms(b):
    return math.sqrt(float(np.mean(np.square(b, dtype=np.float64))))


@unittest.skipUnless(HAVE_ENGINE, 'numpy or tkinter not available')
class EngineLoudness(unittest.TestCase):
    def test_steady_level_follows_the_volume_squared(self):
        for vol in (0.5, 1.0):
            e = make_engine(vol)
            b = blocks(e, 330 if vol == 1.0 else 200)
            level = sum(rms(x) for x in b[-60:]) / 60
            self.assertAlmostEqual(level / (E.RMS_MAX * vol ** 2), 1.0, delta=0.06, msg='vol %s' % vol)

    def test_output_never_exceeds_full_scale_and_is_finite(self):
        e = make_engine(1.0, preset='White')
        e.width = 2.0
        e.bin['on'] = e.sw['on'] = e.rh['on'] = True
        b = blocks(e, 150)
        self.assertTrue(all(np.isfinite(x).all() and float(np.abs(x).max()) <= 1.0 for x in b))

    def test_rise_above_the_warning_threshold_takes_seconds(self):
        e = make_engine(1.0, cur=np.full(10, E.OFF))
        e.fade_on, e.safe_until = True, 0.0
        b = [rms(x) for x in blocks(e, 330)]
        final = sum(b[-60:]) / 60
        t90 = next(i for i, v in enumerate(b) if v >= 0.9 * final) * BLK
        self.assertGreater(t90, 3.0)                  # measured about 4.5 s; the rule says about 6 s for the whole rise
        self.assertLess(t90, 8.0)

    def test_pause_fades_to_silence_without_getting_louder(self):
        e = make_engine(0.5)
        blocks(e, 120)
        before = rms(blocks(e, 1)[0])
        e.playing = False
        after = [rms(x) for x in blocks(e, 160)]
        self.assertLess(max(after), before * 1.3)     # a single block of random noise may wobble, but never jumps
        self.assertLess(after[-1], 1e-3 * before)
        self.assertTrue(all(after[i] < after[i - 20] for i in range(40, len(after), 20)))

    def test_volume_zero_makes_no_sound_and_no_blocks(self):
        e = make_engine(0.0)
        self.assertEqual(blocks(e, 20), [])
        self.assertEqual(e.mcur, 0.0)


@unittest.skipUnless(HAVE_ENGINE, 'numpy or tkinter not available')
class Limiter(unittest.TestCase):
    def test_broken_blocks_are_muted(self):
        e = E.Engine(FS)
        bad = np.full((E.H, 2), np.nan)
        self.assertTrue((e.safe(bad, 0.05) == 0).all())
        bad[3, 1] = np.inf
        self.assertTrue((e.safe(bad, 0.05) == 0).all())

    def test_far_too_loud_blocks_are_cut_at_once_to_the_cap(self):
        e = E.Engine(FS)
        rng = np.random.default_rng(3)
        level = 0.05
        out = e.safe(rng.standard_normal((E.H, 2)) * 1e4, level)
        self.assertLessEqual(rms(out), E.SAFE_RMS * level * 1.01)

    def test_overshoot_up_to_twice_the_cap_is_cut_by_a_ramp_inside_the_block(self):
        """Between 1x and 2x over the cap the cut glides from full gain to the needed gain inside the block (no click), so
        that one block may stay above the cap: at most sqrt((1 + g + g*g) / 3) / g with g = 0.5, that is 1.53x (+3.7 dB)."""
        e = E.Engine(FS)
        level = 0.05
        cap = E.SAFE_RMS * level
        h = np.random.default_rng(4).standard_normal((E.H, 2))
        h /= rms(h)
        for over in (1.2, 1.5, 1.9, 1.99):
            e.safe_g = 1.0
            ratio = rms(e.safe(h * cap * over, level)) / cap
            self.assertLess(ratio, 1.53, msg='over %s' % over)
            self.assertGreater(ratio, 1.0, msg='over %s' % over)     # documents the behaviour: the first block is not cut to the cap

    def test_quiet_blocks_pass_untouched(self):
        e = E.Engine(FS)
        h = np.random.default_rng(5).standard_normal((E.H, 2)) * 0.001
        self.assertTrue(np.array_equal(e.safe(h, 0.05), h))


if __name__ == '__main__':
    unittest.main()
