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


def check_payload_size(archive):
    """Compare the declared FILE_SIZE with the uncompressed ZIP entry size."""
    limit = 64 * 1024
    with archive.open(PROPS) as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("payload_properties.txt 超出 64 KiB 检查上限")
    declared = None
    for line in raw.decode("utf-8-sig").splitlines():
        name, sep, value = line.partition("=")
        if name.strip() != "FILE_SIZE":
            continue
        if declared is not None:
            raise ValueError("FILE_SIZE 重复")
        value = value.strip()
        if not sep or not value.isascii() or not value.isdecimal() or len(value) > 20:
            raise ValueError("FILE_SIZE 应为最多 20 位的十进制字节数")
        declared = int(value)
    if declared is None:
        raise ValueError("属性文件中缺少 FILE_SIZE")
    actual = archive.getinfo(PAYLOAD).file_size
    if declared != actual:
        raise ValueError(f"FILE_SIZE 声明为 {declared} 字节，ZIP 条目记录为 {actual} 字节")
    return declared


def inspect_zip(source, *, check_crc=False, check_size=False):
    try:
        return _inspect_zip(source, check_crc, check_size)
    except (zlib.error, lzma.LZMAError, EOFError, zipfile.BadZipFile) as exc:
        raise ValueError("ZIP 目录、压缩数据或 CRC 校验异常") from exc


def _inspect_zip(source, check_crc, check_size):
    with zipfile.ZipFile(source) as archive:
        names = archive.namelist()
        for name in (PAYLOAD, PROPS, META, SCRIPT):
            if names.count(name) > 1:
                raise ValueError("关键条目重复：" + name)
        result = {"metadata": META in names, "properties": PROPS in names}
        if check_size:
            if PAYLOAD not in names or PROPS not in names:
                raise ValueError("大小核对需要 payload.bin 和 payload_properties.txt")
            result["declared_payload_bytes"] = check_payload_size(archive)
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
    parser.add_argument("--check-size", action="store_true", help="compare FILE_SIZE with the ZIP directory")
    args = parser.parse_args()
    try:
        result = inspect_zip(args.zipfile, check_crc=args.check_crc, check_size=args.check_size)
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
