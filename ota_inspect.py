"""Read Android OTA ZIP layout and payload header without extracting files."""
import argparse
import json
import struct
import sys
import zipfile
import zlib
import lzma

PAYLOAD = "payload.bin"
PROPS = "payload_properties.txt"
META = "META-INF/com/android/metadata"
SCRIPT = "META-INF/com/google/android/updater-script"


def inspect_zip(source, *, check_crc=False):
    try:
        return _inspect_zip(source, check_crc)
    except (zlib.error, lzma.LZMAError, EOFError, zipfile.BadZipFile) as exc:
        raise ValueError("ZIP 目录、压缩数据或 CRC 校验异常") from exc


def _inspect_zip(source, check_crc):
    with zipfile.ZipFile(source) as archive:
        names = archive.namelist()
        for name in (PAYLOAD, PROPS, META, SCRIPT):
            if names.count(name) > 1:
                raise ValueError("关键条目重复：" + name)
        result = {"metadata": META in names, "properties": PROPS in names}
        if check_crc:
            if archive.testzip() is not None:
                raise ValueError("ZIP 条目读取或 CRC 校验失败")
            result["crc_ok"] = True
        if PAYLOAD not in names:
            result["layout"] = "legacy-script" if SCRIPT in names else "unknown"
            return result
        entry = archive.getinfo(PAYLOAD)
        with archive.open(entry) as stream:
            header = stream.read(24)
        if len(header) < 20 or header[:4] != b"CrAU":
            raise ValueError("payload.bin 文件头缺失或标识错误")
        version, manifest = struct.unpack(">QQ", header[4:20])
        if version not in (1, 2):
            raise ValueError("暂不支持的 payload 版本：" + str(version))
        if version == 2 and len(header) < 24:
            raise ValueError("v2 文件头不完整")
        signature = int.from_bytes(header[20:24], "big") if version == 2 else 0
        offset = (24 if version == 2 else 20) + manifest + signature
        if not manifest or offset > entry.file_size:
            raise ValueError("清单为空或声明的元数据长度超出文件范围")
        result.update(layout="payload", version=version, payload_bytes=entry.file_size,
                      manifest_bytes=manifest, metadata_signature_bytes=signature,
                      data_offset=offset, stored=entry.compress_type == zipfile.ZIP_STORED)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zipfile")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check-crc", action="store_true", help="read all entries and check ZIP CRCs")
    args = parser.parse_args()
    try:
        result = inspect_zip(args.zipfile, check_crc=args.check_crc)
    except (OSError, EOFError, RuntimeError, ValueError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result))
    else:
        for name, value in result.items():
            print(f"{name}: {value}")
    return int(result["layout"] == "unknown")


if __name__ == "__main__":
    sys.exit(main())
