import unittest

import index_variant


def entry(arch, **extra):
    return {"digest": f"sha256:{arch}", "platform": {"architecture": arch, "os": "linux", **extra}}


class AddVariantsTests(unittest.TestCase):
    def test_arm64_gets_v8_and_amd64_is_untouched(self):
        index = {"manifests": [entry("amd64"), entry("arm64")]}
        fixed = index_variant.add_variants(index)
        self.assertNotIn("variant", fixed["manifests"][0]["platform"])
        self.assertEqual(fixed["manifests"][1]["platform"]["variant"], "v8")
        self.assertEqual(fixed["manifests"][1]["digest"], "sha256:arm64")

    def test_existing_variant_is_kept(self):
        index = {"manifests": [entry("arm64", variant="v9")]}
        self.assertEqual(index_variant.add_variants(index)["manifests"][0]["platform"]["variant"], "v9")

    def test_create_args_carry_annotations_and_fixed_descriptors(self):
        index = {"annotations": {"b": "2", "a": "1"}, "manifests": [entry("amd64"), entry("arm64")]}
        args = index_variant.create_args(index)
        self.assertEqual(args[:4], ["--annotation", "index:a=1", "--annotation", "index:b=2"])
        self.assertEqual(len(args), 6)
        self.assertIn('"variant":"v8"', args[5])
        self.assertNotIn("variant", args[4])


if __name__ == "__main__":
    unittest.main()
