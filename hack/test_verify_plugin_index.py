import unittest

from verify_plugin_index import verify


class PluginIndexTest(unittest.TestCase):
    def test_requires_arm_variant_and_index(self):
        index = {
            "mediaType": "application/vnd.oci.image.index.v1+json",
            "manifests": [
                {"platform": {"os": "linux", "architecture": "amd64"}},
                {"platform": {"os": "linux", "architecture": "arm64", "variant": "v8"}},
            ],
        }
        verify(index)
        del index["manifests"][1]["platform"]["variant"]
        with self.assertRaises(ValueError):
            verify(index)
        index["mediaType"] = "application/vnd.oci.image.manifest.v1+json"
        with self.assertRaises(ValueError):
            verify(index)
