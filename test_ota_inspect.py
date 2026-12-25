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
        with self.assertRaisesRegex(ValueError, "ZIP"):
            inspect_zip(io.BytesIO(b"not a zip"))

    def test_crc_success(self):
        self.assertTrue(inspect_zip(sample((SCRIPT, b"demo")), check_crc=True)["crc_ok"])

    def test_crc_outside_header(self):
        header = b"CrAU" + struct.pack(">QQI", 2, 1, 0)
        data = sample((PAYLOAD, header + b"x" * 9000 + b"end-marker")).getvalue()
        broken = io.BytesIO(data.replace(b"end-marker", b"bad-marker"))
        self.assertNotIn("crc_ok", inspect_zip(broken))
        with self.assertRaisesRegex(ValueError, "CRC"):
            inspect_zip(broken, check_crc=True)

    def test_bad_deflate_block(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(PAYLOAD, b"CrAU" * 50)
        data = bytearray(buf.getvalue())
        name_len, extra_len = struct.unpack_from("<HH", data, 26)
        data[30 + name_len + extra_len] |= 0b110
        with self.assertRaisesRegex(ValueError, "压缩数据"):
            inspect_zip(io.BytesIO(data))
