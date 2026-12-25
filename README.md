# OTA ZIP Inspect

离线查看 Android 更新包结构。读取 ZIP 目录和根目录下 `payload.bin` 的前 24 字节，不解包到磁盘，不连接手机。

## 快速开始

需要 Python 3.9 或更新版本，仅使用标准库。

```sh
python ota_inspect.py update.zip
python ota_inspect.py update.zip --json
python ota_inspect.py update.zip --check-crc --json
python -m unittest -v
```

| layout | 含义 |
| --- | --- |
| payload | 找到 CrAU v1/v2 文件头，且声明的元数据长度在条目范围内 |
| legacy-script | 未找到根目录 payload，检测到传统 updater-script 路径 |
| unknown | 未找到上述特征，例如外层还包着一层目录 |

`stored` 表示 payload 在 ZIP 中未经压缩。`data_offset` 是从解压后的 payload 开头计算的数据区偏移量，单位为字节。工具还报告 metadata 和 payload_properties.txt 是否存在。

退出码 0 表示识别出结构，1 表示未知结构，2 表示读取失败、关键条目重复或文件头异常。测试包由单元测试在内存中生成。

## 排查下载损坏

先运行 `python ota_inspect.py update.zip --check-size --json`，快速比对 `payload_properties.txt` 中的 `FILE_SIZE` 和 ZIP 目录记录的 payload 未压缩大小。匹配时新增 `declared_payload_bytes` 字段。属性文件超过 64 KiB、字段缺失、重复、格式错误或大小不一致时退出码为 2。此选项仅适用于包含这两个文件的包。

这一步只比较两处记录，无法发现等长的内容损坏。可以和 `--check-crc` 一起使用，先核对大小再检查全部条目。

默认只检查结构。如需排查文件传输错误，添加 `--check-crc`。程序会在内存中分块读取所有条目，成功后输出 `crc_ok: true`。检查大文件需要更长时间，请仅对来源可信且大小合理的包执行完整检查。发现 CRC 不匹配或压缩数据损坏时退出码为 2。

## 使用边界

CRC 仅用于检测意外损坏。工具不解析分区清单，不区分全量与增量，不验证厂商签名或机型兼容性。识别成功不能作为刷机依据。

格式参考 [AOSP update_engine](https://android.googlesource.com/platform/system/update_engine/+/refs/heads/main/update_metadata.proto)。
