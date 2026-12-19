#!/usr/bin/env python3
"""Build a complete Ukrainian E03 PAK for Tell Me Why (UE4 PAK v5).

Inputs:
  - original E03 localization PAK (source of LOCRES keys / structure)
  - current Ukrainian PAK (source of the 7 Cyrillic-capable .ufont assets)
  - Translations/E03 JSON directory

The output uses the Content mount point and contains only E03 localization
resources for en/en-US plus the seven shared font assets. It does not modify inputs.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import struct
import zipfile
import zlib
from collections import defaultdict
from pathlib import Path

PAK_MAGIC = 0x5A6F12E1
PAK_VERSION = 5
CONTENT_MOUNT = "../../../TME/Content/"
MARKER_RE = re.compile(r"\[\|\d+\]")
PLACEHOLDER_RE = re.compile(r"\{[^{}]+\}")


def read_fstring(f) -> str:
    raw = f.read(4)
    if len(raw) != 4:
        raise ValueError("Unexpected EOF in FString length")
    n = struct.unpack("<i", raw)[0]
    if n == 0:
        return ""
    if n < 0:
        data = f.read(-n * 2)
        if len(data) != -n * 2:
            raise ValueError("Unexpected EOF in UTF-16 FString")
        return data[:-2].decode("utf-16le")
    data = f.read(n)
    if len(data) != n:
        raise ValueError("Unexpected EOF in UTF-8 FString")
    return data[:-1].decode("utf-8")


def write_fstring(value: str) -> bytes:
    if not isinstance(value, str):
        raise TypeError("FString value must be str")
    if value == "":
        return struct.pack("<i", 0)
    try:
        data = value.encode("ascii") + b"\0"
        return struct.pack("<i", len(data)) + data
    except UnicodeEncodeError:
        data = (value + "\0").encode("utf-16le")
        return struct.pack("<i", -(len(data) // 2)) + data


def read_pak_index(path: Path):
    with path.open("rb") as f:
        f.seek(-44, 2)
        footer = f.read(44)
        if len(footer) != 44:
            raise ValueError(f"Invalid PAK footer: {path}")
        magic, version, index_offset, index_size = struct.unpack_from("<IIQQ", footer)
        index_sha = footer[24:44]
        if magic != PAK_MAGIC or version != PAK_VERSION:
            raise ValueError(f"Unsupported PAK format in {path}: magic={magic:#x}, version={version}")
        f.seek(index_offset)
        index_data = f.read(index_size)
        if len(index_data) != index_size or hashlib.sha1(index_data).digest() != index_sha:
            raise ValueError(f"PAK index SHA-1/size validation failed: {path}")
        from io import BytesIO
        idx = BytesIO(index_data)
        mount = read_fstring(idx)
        count_raw = idx.read(4)
        if len(count_raw) != 4:
            raise ValueError("Truncated PAK index")
        count = struct.unpack("<i", count_raw)[0]
        if count < 0 or count > 100000:
            raise ValueError(f"Unreasonable PAK entry count: {count}")
        entries = {}
        for _ in range(count):
            name = read_fstring(idx)
            offset, csize, usize, method = struct.unpack("<QQQI", idx.read(28))
            sha = idx.read(20)
            if len(sha) != 20:
                raise ValueError("Truncated PAK entry SHA-1")
            blocks = []
            if method:
                nb_raw = idx.read(4)
                if len(nb_raw) != 4:
                    raise ValueError("Truncated compression block count")
                nb = struct.unpack("<I", nb_raw)[0]
                if nb > 100000:
                    raise ValueError("Unreasonable compression block count")
                for _ in range(nb):
                    blocks.append(struct.unpack("<QQ", idx.read(16)))
            trailer = idx.read(5)
            if len(trailer) != 5:
                raise ValueError("Truncated PAK entry trailer")
            if name in entries:
                raise ValueError(f"Duplicate path in PAK index: {name}")
            entries[name] = {
                "offset": offset, "csize": csize, "usize": usize,
                "method": method, "sha1": sha, "blocks": blocks,
            }
        if idx.tell() != index_size:
            raise ValueError(f"Unparsed trailing bytes in PAK index: {index_size - idx.tell()}")
        footer_start = path.stat().st_size - 44
        padding_size = footer_start - (index_offset + index_size)
        if padding_size < 0 or padding_size > 16:
            raise ValueError("PAK index/footer layout is invalid")
        if padding_size:
            with path.open("rb") as check_file:
                check_file.seek(index_offset + index_size)
                if check_file.read(padding_size) != b"\0" * padding_size:
                    raise ValueError("Unexpected non-zero padding between PAK index and footer")
        return mount, entries


def extract_pak_entry(path: Path, entry: dict) -> bytes:
    offset = entry["offset"]
    method = entry["method"]
    blocks = entry["blocks"]
    stored_parts = []
    with path.open("rb") as f:
        if method == 0:
            f.seek(offset + 53)
            stored = f.read(entry["csize"])
            if len(stored) != entry["csize"]:
                raise ValueError("Truncated uncompressed PAK entry")
            stored_parts.append(stored)
            data = stored
        elif method == 1:
            decoded_parts = []
            for start, end in blocks:
                if end < start:
                    raise ValueError("Invalid compression block range")
                f.seek(offset + start)
                raw = f.read(end - start)
                if len(raw) != end - start:
                    raise ValueError("Truncated compressed PAK block")
                stored_parts.append(raw)
                decoded_parts.append(zlib.decompress(raw))
            data = b"".join(decoded_parts)
        else:
            raise ValueError(f"Unsupported PAK compression method: {method}")
    stored_data = b"".join(stored_parts)
    if len(stored_data) != entry["csize"]:
        raise ValueError("Stored PAK entry size mismatch")
    # UE4's index SHA-1 is over stored bytes, including compressed blocks.
    if hashlib.sha1(stored_data).digest() != entry["sha1"]:
        raise ValueError("PAK entry stored-data SHA-1 mismatch")
    if len(data) != entry["usize"]:
        raise ValueError("PAK entry uncompressed size mismatch")
    return data


def read_locres(blob: bytes):
    if len(blob) < 29:
        raise ValueError("LOCRES file is too short")
    string_offset = struct.unpack_from("<q", blob, 17)[0]
    if not (25 <= string_offset < len(blob)):
        raise ValueError("LOCRES string-table offset is out of range")

    def get_string(data: bytes, pos: int):
        if pos + 4 > len(data):
            raise ValueError("Truncated LOCRES FString length")
        n = struct.unpack_from("<i", data, pos)[0]
        pos += 4
        if n == 0:
            return "", pos
        if n < 0:
            byte_count = -n * 2
            if pos + byte_count > len(data):
                raise ValueError("Truncated LOCRES UTF-16 FString")
            return data[pos:pos + byte_count - 2].decode("utf-16le"), pos + byte_count
        if pos + n > len(data):
            raise ValueError("Truncated LOCRES UTF-8 FString")
        return data[pos:pos + n - 1].decode("utf-8"), pos + n

    p = 25
    namespace_count = struct.unpack_from("<i", blob, p)[0]
    p += 4
    if namespace_count < 0 or namespace_count > 100000:
        raise ValueError("Invalid LOCRES namespace count")
    records = []
    for _ in range(namespace_count):
        namespace, p = get_string(blob, p)
        key_count = struct.unpack_from("<i", blob, p)[0]
        p += 4
        if key_count < 0 or key_count > 1000000:
            raise ValueError("Invalid LOCRES key count")
        for _ in range(key_count):
            key, p = get_string(blob, p)
            key_hash, string_index = struct.unpack_from("<Ii", blob, p)
            p += 8
            records.append((namespace, key, key_hash, string_index))
    if p != string_offset:
        raise ValueError(f"LOCRES namespace block ends at {p}, string table starts at {string_offset}")

    string_count = struct.unpack_from("<i", blob, string_offset)[0]
    if string_count < 0 or string_count > 2000000:
        raise ValueError("Invalid LOCRES string count")
    q = string_offset + 4
    strings = []
    for _ in range(string_count):
        value, q = get_string(blob, q)
        strings.append(value)
    for _, _, _, index in records:
        if index < 0 or index >= len(strings):
            raise ValueError("LOCRES string index out of range")
    if q != len(blob):
        raise ValueError(f"Unexpected trailing bytes after LOCRES string table: {len(blob) - q}")
    return records, strings, blob[:17]


def write_locres(header: bytes, records, translated_strings) -> bytes:
    groups = {}
    for namespace, key, key_hash, new_index in records:
        groups.setdefault(namespace, []).append((key, key_hash, new_index))
    namespace_body = struct.pack("<i", len(groups))
    for namespace, values in groups.items():
        namespace_body += write_fstring(namespace) + struct.pack("<i", len(values))
        for key, key_hash, new_index in values:
            namespace_body += write_fstring(key) + struct.pack("<Ii", key_hash, new_index)
    string_offset = 17 + 8 + len(namespace_body)
    string_table = struct.pack("<i", len(translated_strings))
    string_table += b"".join(write_fstring(s) for s in translated_strings)
    return header + struct.pack("<q", string_offset) + namespace_body + string_table


def load_translations(directory: Path):
    result = {"GT": {}, "VO": {}}
    files = sorted(directory.glob("*.json"))
    if len(files) < 54:
        raise ValueError(f"Expected full E03 translation set (at least 54 JSON files), found {len(files)}")
    for file_path in files:
        kind = "VO" if "_vo_part" in file_path.name else "GT"
        data = json.loads(file_path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError(f"Top-level JSON object expected: {file_path.name}")
        for raw_key, item in data.items():
            if not isinstance(item, dict) or not isinstance(item.get("uk"), str) or not item["uk"]:
                raise ValueError(f"Missing non-empty uk translation: {file_path.name}: {raw_key}")
            if "|" in raw_key:
                namespace, key = raw_key.split("|", 1)
            else:
                namespace, key = "", raw_key
            pair = (namespace, key)
            if pair in result[kind]:
                raise ValueError(f"Duplicate translation key in {kind}: {raw_key}")
            result[kind][pair] = {**item, "_raw_key": raw_key, "_file": file_path.name}
    return result, len(files)


def map_translations(kind: str, records, strings, translations):
    by_pair = {(ns, key): (h, i, strings[i]) for ns, key, h, i in records}
    by_key = defaultdict(list)
    by_english = defaultdict(list)
    for ns, key, h, i in records:
        by_key[key].append((ns, key, h, i, strings[i]))
        by_english[strings[i]].append((ns, key, h, i, strings[i]))

    mapped = {}
    fallback_by_english = []
    for requested_pair, value in translations.items():
        namespace, key = requested_pair
        candidate = None
        if requested_pair in by_pair:
            h, i, source_text = by_pair[requested_pair]
            candidate = (namespace, key, h, i, source_text)
        else:
            same_key = by_key.get(key, [])
            if len(same_key) == 1:
                candidate = same_key[0]
            elif len(same_key) > 1:
                same_en = [c for c in same_key if c[4] == value.get("en")]
                if len(same_en) == 1:
                    candidate = same_en[0]
            if candidate is None:
                same_en = by_english.get(value.get("en", ""), [])
                if len(same_en) == 1:
                    candidate = same_en[0]
                    fallback_by_english.append((value["_file"], value["_raw_key"], candidate[1]))
        if candidate is None:
            raise ValueError(f"Cannot unambiguously map {kind} translation: {value['_file']} / {value['_raw_key']}")
        actual_pair = (candidate[0], candidate[1])
        if actual_pair in mapped:
            raise ValueError(f"Two JSON rows map to the same {kind} LOCRES key: {actual_pair}")
        if MARKER_RE.findall(value.get("en", "")) != MARKER_RE.findall(value["uk"]):
            raise ValueError(f"VO timing marker mismatch: {value['_file']} / {value['_raw_key']}")
        if PLACEHOLDER_RE.findall(value.get("en", "")) != PLACEHOLDER_RE.findall(value["uk"]):
            raise ValueError(f"Placeholder mismatch: {value['_file']} / {value['_raw_key']}")
        mapped[actual_pair] = value["uk"]
    missing = [(ns, key) for ns, key, _, _ in records if (ns, key) not in mapped]
    extras = set(mapped) - {(ns, key) for ns, key, _, _ in records}
    if missing or extras or len(mapped) != len(records):
        raise ValueError(f"{kind} coverage mismatch: missing={len(missing)}, extra={len(extras)}, mapped={len(mapped)}, source={len(records)}")
    return mapped, fallback_by_english


def build_pak(output: Path, files: dict[str, bytes], mount: str):
    pak = bytearray()
    index_entries = []
    for name, data in files.items():
        offset = len(pak)
        sha = hashlib.sha1(data).digest()
        local_header = struct.pack("<QQQI", 0, len(data), len(data), 0) + sha + b"\0" + struct.pack("<I", 0)
        if len(local_header) != 53:
            raise AssertionError("Unexpected uncompressed entry header size")
        pak += local_header
        pak += data
        index_record = struct.pack("<QQQI", offset, len(data), len(data), 0) + sha + b"\0" + struct.pack("<I", 0)
        index_entries.append((name, index_record))
    index_blob = write_fstring(mount) + struct.pack("<i", len(index_entries))
    for name, record in index_entries:
        index_blob += write_fstring(name) + record
    index_offset = len(pak)
    pak += index_blob
    pak += struct.pack("<IIQQ", PAK_MAGIC, PAK_VERSION, index_offset, len(index_blob))
    pak += hashlib.sha1(index_blob).digest()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(pak)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-pak", type=Path, required=True)
    parser.add_argument("--fonts-pak", type=Path, required=True)
    parser.add_argument("--translations", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--zip", dest="zip_path", type=Path, required=True)
    args = parser.parse_args()

    source_mount, source_entries = read_pak_index(args.source_pak)
    if source_mount != "../../../TME/Content/Localization/":
        raise ValueError(f"Unexpected source mount point: {source_mount}")
    font_mount, font_entries = read_pak_index(args.fonts_pak)
    if font_mount != CONTENT_MOUNT:
        raise ValueError(f"Unexpected font PAK mount point: {font_mount}")

    translations, json_file_count = load_translations(args.translations)
    output_files = {}
    report_resources = {}
    for kind in ("GT", "VO"):
        source_path = f"Game_{kind}_E03/en/Game_{kind}_E03.locres"
        source_blob = extract_pak_entry(args.source_pak, source_entries[source_path])
        records, source_strings, header = read_locres(source_blob)
        mapped, english_fallbacks = map_translations(kind, records, source_strings, translations[kind])
        translated_strings = []
        rebuilt_records = []
        expected_values = {}
        for namespace, key, key_hash, _old_index in records:
            uk = mapped[(namespace, key)]
            new_index = len(translated_strings)
            translated_strings.append(uk)
            rebuilt_records.append((namespace, key, key_hash, new_index))
            expected_values[(namespace, key)] = uk
        locres = write_locres(header, rebuilt_records, translated_strings)
        check_records, check_strings, _ = read_locres(locres)
        if [(n, k, h) for n, k, h, _ in check_records] != [(n, k, h) for n, k, h, _ in records]:
            raise ValueError(f"LOCRES key order/hash changed for {kind}")
        for n, k, _h, idx in check_records:
            if check_strings[idx] != expected_values[(n, k)]:
                raise ValueError(f"LOCRES output translation mismatch: {kind} {n}|{k}")
        for culture in ("en", "en-US"):
            output_files[f"Localization/Game_{kind}_E03/{culture}/Game_{kind}_E03.locres"] = locres
        report_resources[kind] = {
            "records": len(records), "strings": len(check_strings),
            "english_key_fallbacks": len(english_fallbacks),
            "fallbacks": english_fallbacks, "locres_bytes": len(locres),
        }

    font_names = [name for name in font_entries if name.lower().endswith(".ufont")]
    if len(font_names) != 7:
        raise ValueError(f"Expected 7 E03 font assets, found {len(font_names)}")
    for font_name in font_names:
        output_files[font_name] = extract_pak_entry(args.fonts_pak, font_entries[font_name])

    if len(output_files) != 11:
        raise ValueError(f"Expected exactly 11 PAK files (4 LOCRES + 7 fonts), found {len(output_files)}")
    build_pak(args.output, output_files, CONTENT_MOUNT)

    check_mount, check_entries = read_pak_index(args.output)
    if check_mount != CONTENT_MOUNT or set(check_entries) != set(output_files):
        raise ValueError("Built PAK mount point or file list validation failed")
    for name, expected in output_files.items():
        if extract_pak_entry(args.output, check_entries[name]) != expected:
            raise ValueError(f"Built PAK byte-for-byte validation failed: {name}")
    if any(
        name.startswith("Localization/Game_GT_E01/")
        or name.startswith("Localization/Game_VO_E01/")
        or name.startswith("Localization/Game_GT_E02/")
        or name.startswith("Localization/Game_VO_E02/")
        for name in check_entries
    ):
        raise ValueError("Unexpected E01/E02 localization resources in E03 output")

    args.zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        archive.write(args.output, arcname=args.output.name)
    with zipfile.ZipFile(args.zip_path, "r") as archive:
        if archive.namelist() != [args.output.name]:
            raise ValueError("Release ZIP must contain exactly one PAK file")
        if archive.read(args.output.name) != args.output.read_bytes():
            raise ValueError("Release ZIP round-trip verification failed")

    report = {
        "json_files": json_file_count,
        "pak_mount": check_mount,
        "pak_entries": len(check_entries),
        "pak_bytes": args.output.stat().st_size,
        "pak_sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
        "zip_bytes": args.zip_path.stat().st_size,
        "zip_sha256": hashlib.sha256(args.zip_path.read_bytes()).hexdigest(),
        "resources": report_resources,
        "fonts": [
            {"path": name, "bytes": len(output_files[name]), "sha256": hashlib.sha256(output_files[name]).hexdigest()}
            for name in font_names
        ],
    }
    report_path = args.output.with_suffix(".build-report.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
