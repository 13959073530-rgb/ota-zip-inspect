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
    payload = b"CrAU" + struct.pack(">QQI", 2, 3, 0) + b"abc"

    def test_size_with_bom_and_crlf(self):
        props = b"\xef\xbb\xbfFILE_SIZE=27\r\nOTHER=1\r\n"
        data = sample((PAYLOAD, self.payload), (PROPS, props))
        result = inspect_zip(data, check_size=True, check_crc=True)
        self.assertEqual(result["declared_payload_bytes"], result["payload_bytes"])
        self.assertTrue(result["crc_ok"])

    def test_size_mismatch_is_opt_in(self):
        data = sample((PAYLOAD, self.payload), (PROPS, b"FILE_SIZE=999"))
        self.assertEqual(inspect_zip(data)["layout"], "payload")
        with self.assertRaisesRegex(ValueError, "999.*27"):
            inspect_zip(data, check_size=True)

    def test_invalid_properties(self):
        for raw in (b"", b"FILE_SIZE=-1", b"FILE_SIZE=27\nFILE_SIZE=27",
                    b"FILE_SIZE=2.7", b"FILE_SIZE", b"FILE_SIZE=" + b"0" * 5000):
            with self.subTest(raw=raw[:40]), self.assertRaisesRegex(ValueError, "FILE_SIZE"):
                inspect_zip(sample((PAYLOAD, self.payload), (PROPS, raw)), check_size=True)

    def test_properties_limit(self):
        with self.assertRaisesRegex(ValueError, "64 KiB"):
            inspect_zip(sample((PAYLOAD, self.payload), (PROPS, b"x" * 65537)), check_size=True)

    def test_size_requires_both_entries(self):
        for entry in ((PAYLOAD, self.payload), (PROPS, b"FILE_SIZE=27")):
            with self.assertRaisesRegex(ValueError, "大小核对"):
                inspect_zip(sample(entry), check_size=True)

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
