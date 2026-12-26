import csv
import json
from pathlib import Path
import tempfile
import unittest

from summary import expected, read, stats


class TraceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        (self.out / "timing-0-C.json").write_text(json.dumps(dict(code=0, mode="C")))
        self.rows = []
        for i, (phase, offset, width, height, edit) in enumerate(expected()):
            first, last = offset // 28, (offset + height - 1) // 28
            self.rows.append(dict(i=i, phase=phase, offset=offset, width=width, height=height,
                                  edit=edit, first=first, last=last, cpu=1, request=10*i,
                                  gpuStart=1, gpuEnd=2, completed=3, scale=2,
                                  hits=last-first+1, built=0, bytes=0))

    def parse(self, mode="C"):
        with (self.out / "timing-0-C.csv").open("w") as f:
            f.write("META 1 1800 1169 120 0 0 0 1\n")
            writer = csv.DictWriter(f, fieldnames=self.rows[0])
            writer.writeheader()
            writer.writerows(self.rows)
        if mode in "DE":
            (self.out / "timing-0-C.csv").rename(self.out / f"timing-0-{mode}.csv")
            (self.out / f"timing-0-{mode}.json").write_text(json.dumps(dict(code=0, mode=mode)))
        return read(self.out, "timing-0-" + mode)[2]

    def surfaces(self):
        for i, row in enumerate(self.rows):
            row.update(surfaceID=i+1, reused=0, surfaces=1, presented=0, notified=0)

    def test_front_cannot_be_reused(self):
        self.surfaces()
        self.rows[2]["surfaceID"] = self.rows[1]["surfaceID"]
        with self.assertRaises(ValueError):
            self.parse("D")

    def test_no_reuse_on_resize(self):
        self.surfaces()
        self.rows[278]["reused"] = 1
        with self.assertRaises(ValueError):
            self.parse("D")

    def test_no_drawable_time_for_surface(self):
        self.surfaces()
        self.rows[12]["presented"] = 42
        with self.assertRaises(ValueError):
            self.parse("D")

    def test_observer_failure_kept_separate(self):
        self.surfaces()
        self.parse("D")
        (self.out / "timing-0-D.csv").rename(self.out / "observe-0-D.csv")
        (self.out / "observe-0-D.json").write_text(json.dumps(dict(code=4, mode="D")))
        (self.out / "observe-0-D.err").write_text("OBS_WINDOW_RETAINED\n")
        with self.assertRaises(ValueError):
            read(self.out, "observe-0-D")
        self.assertEqual(read(self.out, "observe-0-D", observation=True)[0]["code"], 4)
        (self.out / "observe-0-D.json").write_text(json.dumps(dict(code=2, mode="D")))
        with self.assertRaises(ValueError):
            read(self.out, "observe-0-D", observation=True)

    def test_valid_surface(self):
        self.surfaces()
        self.assertEqual(len(self.parse("D")), 290)

    def regions(self):
        self.surfaces()
        for row in self.rows:
            updated = 15 if not row["i"] else int(row["phase"] == 2)
            row.update(patched=updated, built=updated, hits=row["hits"]-updated,
                       bytes=updated * 28 * row["width"] * 16,
                       storeBytes=720 * 672 * 16,
                       pieces=1 + int(row["offset"] % 672 + row["height"] > 672))

    def test_valid_regions(self):
        self.regions()
        self.assertEqual(len(self.parse("E")), 290)

    def test_reject_extra_patch(self):
        self.regions()
        self.rows[61]["patched"] = 1
        with self.assertRaises(ValueError):
            self.parse("E")

    def test_reject_missing_wrap(self):
        self.regions()
        next(row for row in self.rows if row["pieces"] == 2)["pieces"] = 1
        with self.assertRaises(ValueError):
            self.parse("E")

    def test_reject_invalid_store_size(self):
        self.regions()
        self.rows[120]["storeBytes"] = 0
        with self.assertRaises(ValueError):
            self.parse("E")

    def test_trace(self):
        self.assertEqual(len(self.parse()), 290)

    def test_duplicate(self):
        self.rows[2] = self.rows[1]
        with self.assertRaises(ValueError):
            self.parse()

    def test_lost(self):
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.parse()

    def test_bad_offset(self):
        self.rows[62]["offset"] += 1
        with self.assertRaises(ValueError):
            self.parse()

    def test_missing_gpu(self):
        self.rows[-1]["completed"] = 0
        with self.assertRaises(ValueError):
            self.parse()

    def test_statistics(self):
        self.assertEqual(stats(range(1, 21)), dict(n=20, median=10.5, p95=19, max=20))


if __name__ == "__main__":
    unittest.main()
