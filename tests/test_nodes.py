"""The arithmetic of SUPRfox's own nodes. Needs PyTorch, which only the Python of an installation has (manage.py test --units uses it)."""
import math, os, sys, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "comfy_nodes"))
try:
    import torch
    from suprfox_fill import SuprfoxFillArea, SuprfoxMatchTone, blur, widen
except ImportError:
    torch = None
try:
    from suprfox_faster import SuprfoxFaster
except ImportError:             # needs PyAV too, ComfyUI brings it along
    SuprfoxFaster = None


@unittest.skipUnless(torch, "no PyTorch in this Python")
class RedrawnArea(unittest.TestCase):
    """A wall with an oval thing in front of it. The mask follows the thing and is grown by 12 pixels, as inpaint does it."""

    def setUp(self):
        torch.manual_seed(1)
        self.h, self.w = 384, 680
        y, x = torch.meshgrid(torch.arange(self.h), torch.arange(self.w), indexing="ij")
        self.wall = torch.stack([0.45 + 0.1 * x / self.w, 0.45 + 0.05 * y / self.h, 0.5 - 0.1 * x / self.w])[None] + 0.02 * torch.randn(1, 3, self.h, self.w)
        self.thing = (((x - 340) / 90.0) ** 2 + ((y - 190) / 120.0) ** 2 < 1).float()[None, None]
        self.area = widen(self.thing, 12)

    def scene(self, color):
        edge = blur(self.thing, 1.0)
        return self.wall if color is None else self.wall * (1 - edge) + torch.tensor(color).view(1, 3, 1, 1) * edge

    def redraw(self, before, after, tint=(0.0, 0.0, 0.0)):
        """What the model painted, with a tint over all of it. Returns the largest error of the mean color of the thing and of the ground beside it, before and after."""
        old, goal, soft = self.scene(before), self.scene(after), blur(self.area, 3)
        new = old * (1 - soft) + (goal + torch.tensor(tint).view(1, 3, 1, 1)) * soft
        image = lambda t: t.movedim(1, -1)
        res = SuprfoxMatchTone().run(image(new), image(old), self.area[0])[0].movedim(-1, 1)
        places = self.thing[0, 0] > 0, (self.area[0, 0] > 0) & (widen(self.thing, 5)[0, 0] == 0)
        return [max(float((t - goal)[0][:, p].mean(1).abs().max()) for p in places) for t in (new, res)]

    def test_right_colors_stay(self):
        for name, before, after in (("blue to red", (0.1, 0.15, 0.4), (0.7, 0.1, 0.1)), ("black to dark green", (0.05, 0.05, 0.05), (0.1, 0.25, 0.12)), ("removed", (0.05, 0.05, 0.05), None)):
            self.assertLess(self.redraw(before, after)[1], 0.015, name)

    def test_a_tint_disappears(self):
        for name, before, after, tint in (("removed, too bright", (0.05, 0.05, 0.05), None, (0.08, 0.08, 0.08)), ("removed, too red", (0.05, 0.05, 0.05), None, (0.12, 0.0, -0.02)),
                                          ("replaced, grayish", (0.1, 0.15, 0.4), (0.7, 0.1, 0.1), (0.1, 0.02, -0.06))):
            wrong, right = self.redraw(before, after, tint)
            self.assertGreater(wrong, 0.07, name)
            self.assertLess(right, 0.02, name)

    def test_everything_marked(self):
        """Without surroundings there is nothing to compare with, the picture stays as it is."""
        a, b, m = torch.rand(1, 64, 96, 3), torch.rand(1, 64, 96, 3), torch.ones(1, 64, 96)
        self.assertTrue(torch.equal(SuprfoxMatchTone().run(a, b, m)[0], a))
        self.assertTrue(torch.equal(SuprfoxFillArea().run(b, m)[0], b))

    def test_fill_hides_the_thing(self):
        """Nothing of the thing is left, and the filled area has the colors of the wall."""
        res = SuprfoxFillArea().run(self.scene((0.9, 0.1, 0.1)).movedim(1, -1), self.area[0])[0].movedim(-1, 1)
        self.assertLess(float((res - self.wall)[0][:, self.thing[0, 0] > 0].mean(1).abs().max()), 0.02)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(SuprfoxFaster, "no PyTorch or no PyAV in this Python")
class FasterSpeech(unittest.TestCase):
    RATE = 44100

    def sound(self, channels, seconds=5):
        return {"waveform": (0.3 * torch.sin(2 * math.pi * 200 * torch.arange(self.RATE * seconds) / self.RATE)).repeat(2, channels, 1), "sample_rate": self.RATE}

    def test_shorter_with_the_same_pitch(self):
        for channels in (1, 2):
            for speed in (1.05, 1.5, 2.0):
                with self.subTest(channels=channels, speed=speed):
                    new = SuprfoxFaster().run(self.sound(channels), speed)[0]
                    self.assertEqual((new["waveform"].shape[:2], new["sample_rate"]), ((2, channels), self.RATE))
                    self.assertAlmostEqual(new["waveform"].shape[-1] * speed / self.RATE, 5, delta=0.02)
                    for one in new["waveform"][:, :, self.RATE // 2:self.RATE // 2 + self.RATE].flatten(0, 1):       # one second: the strongest frequency in hertz
                        self.assertEqual(int(torch.fft.rfft(one).abs().argmax()), 200)

    def test_as_spoken(self):
        old = self.sound(1)
        self.assertIs(SuprfoxFaster().run(old, 1.0)[0], old)
