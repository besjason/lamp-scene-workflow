import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

MODULE = Path(__file__).resolve().parents[1] / "scripts/scene_workflow.py"
spec = importlib.util.spec_from_file_location("scene_workflow", MODULE)
workflow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(workflow)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.product = self.root / "product.png"
        product = Image.new("RGBA", (100, 70))
        draw = ImageDraw.Draw(product)
        draw.rectangle((10, 10, 89, 49), fill=(201, 31, 43, 255))
        draw.rectangle((40, 30, 60, 45), fill=(0, 0, 0, 0))
        product.save(self.product)
        self.background = self.root / "background.jpg"
        Image.new("RGB", (300, 180), (210, 209, 205)).save(self.background, quality=95, subsampling=0)
        self.config = {"product": str(self.product), "product_bbox": [10, 10, 90, 50],
                       "output_root": str(self.root/"output")}
        self.job = {"id": "A02", "kind": "pc", "background": str(self.background),
                    "output": "work/scene.jpg", "paired_background": "work/scene-empty.jpg",
                    "size": [300, 180], "body_width": 80, "body_top": 30, "center_x": 150,
                    "ceiling_polyline": [[0, 130], [150, 160], [300, 130]],
                    "minimum_clearance": 60, "approved": False}

    def tearDown(self):
        self.temp.cleanup()

    def test_original_product_and_transparent_hole_are_preserved(self):
        before = workflow.digest(self.product)
        final, lit, qc = workflow.render_job(self.config, self.job, self.root)
        self.assertEqual(final.getpixel((150, 40)), (201, 31, 43))
        self.assertEqual(final.getpixel((150, 55)), lit.getpixel((150, 55)))
        self.assertEqual(before, workflow.digest(self.product))
        self.assertGreaterEqual(qc["minimum_vertical_contour_clearance_px"], 60)

    def test_actual_contour_clearance_rejects_a_fixture_near_the_seam(self):
        job = dict(self.job, body_top=105)
        with self.assertRaisesRegex(ValueError, "clearance"):
            workflow.render_job(self.config, job, self.root)

    def test_export_does_not_crop_an_unmatched_aspect_or_overwrite_input(self):
        out = self.root/"output"
        with self.assertRaisesRegex(ValueError, "Aspect mismatch"):
            workflow.export_scene(self.background, "portrait.jpg", [180, 300], out)
        with self.assertRaises(ValueError):
            workflow.export_scene(self.background, "../escape.jpg", [300, 180], out)
        with self.assertRaises(ValueError):
            workflow.export_scene(self.background, str(self.background), [300, 180], self.root)
        result = workflow.export_scene(self.background, "scene.jpg", [300, 180], out)
        self.assertTrue(result["full_frame_retained"])
        with self.assertRaises(FileExistsError):
            workflow.export_scene(self.background, "scene.jpg", [300, 180], out)

    def test_light_fit_and_transfer_exclude_the_old_fixture(self):
        photo = Image.new("RGBA", (100, 70), (180, 180, 180, 255))
        draw = ImageDraw.Draw(photo)
        draw.ellipse((1, 1, 98, 35), fill=(215, 202, 188, 255))
        draw.rectangle((10, 10, 89, 49), fill=(0, 0, 255, 255))
        path = self.root/"light.png"
        photo.save(path)
        recipe_path = self.root/"recipe.json"
        workflow.write_json(recipe_path, {"source_size": [100, 70],
                                          "body_bbox": [10, 10, 90, 50],
                                          "base_coefficients": [[180, 180, 180]]+[[0, 0, 0]]*5})
        config = dict(self.config, light={"photo": str(path), "recipe": str(recipe_path)})
        final, lit, qc = workflow.render_job(config, self.job, self.root)
        self.assertEqual(final.getpixel((150, 40)), (201, 31, 43))
        # The photographed blue product must not leak through the transparent fan opening.
        self.assertLess(abs(lit.getpixel((150, 55))[2] - 205), 5)
        plain = self.root/"quiet.png"
        Image.new("RGB", (120, 100), (180, 181, 182)).save(plain)
        recipe = workflow.fit_light(plain, [40, 30, 80, 65],
                                     [[0, 0, 28, 25], [90, 0, 120, 25], [0, 75, 30, 100]],
                                     self.root/"fitted.json")
        self.assertLess(recipe["sample_rmse"], 1e-8)
        self.assertTrue(np.isfinite(recipe["base_coefficients"]).all())

    def test_compose_and_finalize_require_approval_and_copy_identical_bytes(self):
        config = dict(self.config, jobs=[self.job])
        path = self.root/"jobs.json"
        workflow.write_json(path, config)
        result = workflow.compose_manifest(path)
        data = workflow.read_json(result["report"])
        with self.assertRaisesRegex(ValueError, "approved"):
            workflow.finalize_delivery(result["report"], self.root/"delivery")
        data["entries"][0]["approved"] = True
        workflow.write_json(result["report"], data)
        completed = workflow.finalize_delivery(result["report"], self.root/"delivery")
        self.assertEqual(completed["count"], 1)
        approved = workflow.read_json(self.root/"delivery/references/approved/delivery-manifest.json")
        self.assertEqual(workflow.digest(data["entries"][0]["final"]),
                         workflow.digest(approved["entries"][0]["final"]))
        self.assertEqual(workflow.validate_delivery(approved)["issues"], [])


if __name__ == "__main__":
    unittest.main()
