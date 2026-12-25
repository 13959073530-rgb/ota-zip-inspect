import io
import struct
import unittest
import warnings
import zipfile

from ota_inspect import inspect_zip, SCRIPT, PAYLOAD, PROPS


def sample(*entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, data in entries:
            z.writestr(name, data)
    return buffer


class OtaTests(unittest.TestCase):
    def test_v2(self):
        header = b"CrAU" + struct.pack(">QQI", 2, 3, 2)
        result = inspect_zip(sample((PAYLOAD, header + b"abcxy"), (PROPS, b"")))
        self.assertEqual(result["data_offset"], 29)
        self.assertTrue(result["properties"])

    def test_v1(self):
        header = b"CrAU" + struct.pack(">QQ", 1, 1)
        self.assertEqual(inspect_zip(sample((PAYLOAD, header + b"x")))["data_offset"], 21)

    def test_bad_headers(self):
        for data in (b"", b"x" * 30, b"CrAU" + struct.pack(">QQ", 2, 1),
                     b"CrAU" + struct.pack(">QQI", 2, 90, 1),
                     b"CrAU" + struct.pack(">QQ", 3, 1)):
            with self.subTest(data=data), self.assertRaises(ValueError):
                inspect_zip(sample((PAYLOAD, data)))

    def test_legacy(self):
        self.assertEqual(inspect_zip(sample((SCRIPT, b"")))["layout"], "legacy-script")

    def test_nested(self):
        self.assertEqual(inspect_zip(sample(("other/payload.bin", b"")))["layout"], "unknown")

    def test_duplicate(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            data = sample((PAYLOAD, b"a"), (PAYLOAD, b"b"))
        with self.assertRaisesRegex(ValueError, "重复"):
            inspect_zip(data)

    def test_not_zip(self):
        with self.assertRaises(zipfile.BadZipFile):
            inspect_zip(io.BytesIO(b"not a zip"))
