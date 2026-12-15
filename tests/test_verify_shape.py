import json
import os
import tempfile
import unittest
from unittest import mock

from sw2sc import features, verify


def box(move=0.0):
    from tests.test_features import sketch
    sk = sketch({1: (0, 0), 2: (10, 0), 3: (10, 10), 4: (0, 10)},
                lines=[(1, 2), (2, 3), (3, 4), (4, 1)])
    sk.name = "Sketch1"
    feats = [features.Feature("sketch", "Sketch1", 0, features.SKETCH, sketch=sk),
             features.Feature("boss", "Boss-Extrude1", 1, features.BOSS, profile="Sketch1", depth_mm=10.0)]
    if move:
        feats.append(features.Feature("move", "Move", 2, "moMoveCopyBody_c", translate=(move, 0.0, 0.0)))
    return features.design("Box", feats, {})


def write(path, design):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(design, fh)


class ShapeDifferenceTests(unittest.TestCase):
    def test_identical_solids_pass_and_a_shifted_solid_fails(self):
        cli = verify.find_cli()
        if not cli:
            self.skipTest("solidcraft-cli not found")
        with tempfile.TemporaryDirectory() as tmp:
            reference = os.path.join(tmp, "reference.solidcraft")
            same = os.path.join(tmp, "same.solidcraft")
            shifted = os.path.join(tmp, "shifted.solidcraft")
            write(reference, box())
            write(same, box())
            write(shifted, box(20.0))
            self.assertTrue(verify.same_shape(cli, reference, same))
            self.assertFalse(verify.same_shape(cli, reference, shifted))

    def test_rebuild_cannot_accept_when_the_shape_check_fails(self):
        cli = verify.find_cli()
        if not cli:
            self.skipTest("solidcraft-cli not found")
        from tests.test_features import sketch
        sk = sketch({1: (0, 0), 2: (10, 0), 3: (10, 10), 4: (0, 10)},
                    lines=[(1, 2), (2, 3), (3, 4), (4, 1)])
        sk.name = "Sketch1"
        feats = [features.Feature("sketch", "Sketch1", 0, features.SKETCH, sketch=sk),
                 features.Feature("boss", "Boss-Extrude1", 1, features.BOSS, profile="Sketch1", depth_mm=10.0)]
        with mock.patch.object(verify, "same_shape", return_value=False):
            self.assertIsNone(verify.rebuild(feats, box(), "Box", cli))

    def test_unavailable_boolean_needs_face_evidence_and_cannot_override_a_mismatch(self):
        cli = verify.find_cli()
        if not cli:
            self.skipTest("solidcraft-cli not found")
        with tempfile.TemporaryDirectory() as tmp:
            reference = os.path.join(tmp, "reference.solidcraft")
            same = os.path.join(tmp, "same.solidcraft")
            shifted = os.path.join(tmp, "shifted.solidcraft")
            write(reference, box())
            write(same, box())
            write(shifted, box(20.0))
            with mock.patch.object(verify, "_difference_volume", return_value=None):
                self.assertTrue(verify.same_shape(cli, reference, same))
                self.assertFalse(verify.same_shape(cli, reference, shifted))
            with mock.patch.object(verify, "_difference_volume", side_effect=[2000.0, 0.0]):
                self.assertFalse(verify.same_shape(cli, reference, same))

    def test_a_failed_difference_is_not_a_match(self):
        self.assertFalse(verify.shape_differences_within(None, None, 1.0))
        self.assertTrue(verify.shape_differences_within(0.5, 0.5, 1000.0))
        self.assertFalse(verify.shape_differences_within(2.0, 0.0, 1000.0))

    def test_curved_surface_axes_ignore_their_sign(self):
        torus = {"name": "F1", "exact": True, "area": 1.0, "centroid": [0.0, 0.0, 0.0],
                 "torus": {"axis": [0.0, 1.0, 0.0], "center": [0.0, 2.5, 0.0],
                           "major": 1.9, "minor": 0.1}}
        flipped = json.loads(json.dumps(torus))
        flipped["torus"]["axis"] = [0.0, -1.0, 0.0]
        cone = {"name": "F2", "exact": True, "area": 1.0, "centroid": [0.0, 0.0, 0.0],
                "cone": {"axis": [0.0, 1.0, 0.0], "apex": [0.0, 0.0, 0.0], "half_angle_deg": 45.0}}
        cone2 = json.loads(json.dumps(cone))
        cone2["cone"]["axis"] = [0.0, -1.0, 0.0]
        self.assertTrue(verify._geometry_close(verify._canonical_face(torus),
                                               verify._canonical_face(flipped), "", 10.0))
        self.assertTrue(verify._geometry_close(verify._canonical_face(cone),
                                               verify._canonical_face(cone2), "", 10.0))

    def test_pattern_blend_copies_become_explicit_blends(self):
        design = {
            "format": "solidcraft/55", "name": "Part", "units": "mm", "params": [],
            "features": [
                {"id": 1, "name": "Box", "type": "extrude", "suppressed": False},
                {"id": 2, "name": "Chamfer1", "type": "chamfer", "suppressed": False,
                 "edges": [[0.0, 0.0, 0.0]], "edge_names": ["F1:top|F1:side:l1"],
                 "distance": "1.0", "angle": "30 deg"},
                {"id": 3, "name": "Pattern1", "type": "pattern", "suppressed": False,
                 "features": [1, 2],
                 "pattern": {"type": "rectangular", "dir1": [1, 0, 0], "count1": "2", "spacing1": "10"}},
            ],
            "next_id": 4,
        }

        def fake_edges(d, _cli, _tmp, raw=None, full=None):
            self.assertEqual(d["features"][2]["features"], [1])
            raw.append(([10.0, 0.0, 0.0], "F9:top|F9:side:l1"))
            return []

        with mock.patch("sw2sc.fillets.body_edges", side_effect=fake_edges):
            expanded = verify.expand_pattern_blends(design, "cli", "tmp")
        self.assertIsNotNone(expanded)
        self.assertEqual(expanded["features"][2]["features"], [1])
        blends = [f for f in expanded["features"] if f["type"] == "chamfer"]
        self.assertEqual(len(blends), 2)
        copy = blends[1]
        self.assertEqual(copy["edges"], [[10.0, 0.0, 0.0]])
        self.assertEqual(copy["edge_names"], ["F9:top|F9:side:l1"])
        self.assertEqual(copy["distance"], "1.0")
        self.assertEqual(copy["angle"], "30 deg")
        self.assertEqual(expanded["next_id"], 5)
        self.assertEqual(len(design["features"]), 3)

    def test_pattern_blend_expansion_handles_nested_patterns(self):
        design = {
            "format": "solidcraft/55", "name": "Part", "units": "mm", "params": [],
            "features": [
                {"id": 1, "name": "Box", "type": "extrude", "suppressed": False},
                {"id": 2, "name": "Chamfer1", "type": "chamfer", "suppressed": False,
                 "edges": [[0.0, 0.0, 0.0]], "edge_names": ["e0"], "distance": "1.0"},
                {"id": 3, "name": "Pattern1", "type": "pattern", "suppressed": False,
                 "features": [1, 2],
                 "pattern": {"type": "rectangular", "dir1": [0, 0, 1], "count1": "2", "spacing1": "7"}},
                {"id": 4, "name": "Pattern2", "type": "pattern", "suppressed": False,
                 "features": [1, 2, 3],
                 "pattern": {"type": "rectangular", "dir1": [0, 0, 1], "count1": "2", "spacing1": "20"}},
            ],
            "next_id": 5,
        }

        def fake_edges(d, _cli, _tmp, raw=None, full=None):
            self.assertEqual(d["features"][2]["features"], [1])
            self.assertEqual(d["features"][3]["features"], [1, 3])
            for z in (7.0, 20.0, 27.0):
                raw.append(([0.0, 0.0, z], f"ez{z:g}"))
            return []

        with mock.patch("sw2sc.fillets.body_edges", side_effect=fake_edges):
            expanded = verify.expand_pattern_blends(design, "cli", "tmp")
        self.assertIsNotNone(expanded)
        copies = sorted(tuple(f["edges"][0]) for f in expanded["features"] if f["type"] == "chamfer")[1:]
        self.assertEqual(copies, [(0.0, 0.0, 7.0), (0.0, 0.0, 20.0), (0.0, 0.0, 27.0)])

    def test_pattern_placements_rejects_unknown_patterns(self):
        self.assertIsNone(verify._pattern_placements({"type": "circular", "count": "4"}))
        self.assertEqual(
            verify._pattern_placements({"type": "rectangular", "dir1": [1, 0, 0], "count1": "2",
                                         "spacing1": "5", "dir2": [0, 0, 1], "count2": "2", "spacing2": "3"}),
            [(0.0, 0.0, 0.0), (0.0, 0.0, 3.0), (5.0, 0.0, 0.0), (5.0, 0.0, 3.0)])


if __name__ == "__main__":
    unittest.main()
