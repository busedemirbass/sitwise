"""Pull alert and drowsy videos out of the public UTA zips, then delete them.

Each zip is about 12 GB. Only the two videos for a subject are read, through
byte ranges, into a temporary file. The temporary file is removed after the
minute rows are written. Nothing from the video is committed.

    python -m ml.uta_fetch --subjects 04 --out ml/results/uta_minutes.csv
"""

from __future__ import annotations

import argparse
import csv
import re
import struct
import subprocess
import sys
import tempfile
import zlib
from dataclasses import dataclass
from pathlib import Path

from ml.fatigue import minute_rows
from ml.uta import write_rows

ZIPS = (
    ("Fold1_part1.zip", "16x8afSOwfbdGAjUbfRFvwGj1ie8Lf5Do"),
    ("Fold1_part2.zip", "1qPoJ06jeznytP_BGJ25hxdQy7eYTTjyk"),
    ("Fold2_part1.zip", "12uVMVLv_kRXzQb4QDdru9RK3G9hzfpPQ"),
    ("Fold2_part2.zip", "1nYGUpqE3x5ZeRLgDeMlUN4K_ccPjM2pe"),
    ("Fold3_part1.zip", "1-JhE5TfkNyr4UbQk6PSkkpI7z-SChkWS"),
    ("Fold3_part2.zip", "1LZU5KfJkFMj2pIkGwb3RjHDazoUfxSYQ"),
    ("Fold4_part1.zip", "1IYKdrjvawf90bG_cfeoWA4rZSymllFbD"),
    ("Fold4_part2.zip", "1zJlASBwABBgVSULQLiia0R_Eqar8_B3D"),
    ("Fold5_part1.zip", "16w30wEgcAbaUr4gx9o4sl_2TbIunD5yA"),
    ("Fold5_part2.zip", "1loOQE1-hoNM5dIOjXHI2Ss5NjjoPZcX6"),
)
LEVELS = ("0", "10")
_MEMBER = re.compile(r"(?:^|/)(\d{2})/(0|5|10)\.[A-Za-z0-9]+$")


@dataclass(frozen=True)
class Member:
    name: str
    method: int
    offset: int
    comp_size: int


def central_directory(tail: bytes, file_size: int) -> list[Member]:
    """Read the zip directory from the end of the file. The body can stay remote."""
    tail_start = file_size - len(tail)
    eocd = tail.rfind(b"PK\x05\x06")
    if eocd < 0:
        raise ValueError("The download is not a zip.")
    cd_size, cd_off = struct.unpack_from("<II", tail, eocd + 12)
    if cd_off == 0xFFFFFFFF:
        locator = tail.rfind(b"PK\x06\x07")
        if locator < 0:
            raise ValueError("The zip is too large and its directory was not found.")
        zoff = struct.unpack_from("<Q", tail, locator + 8)[0]
        rel = zoff - tail_start
        cd_size, cd_off = struct.unpack_from("<QQ", tail, rel + 40)
    start = cd_off - tail_start
    if start < 0 or start + cd_size > len(tail):
        raise ValueError("The zip directory is not in the downloaded tail.")
    return _members(tail[start : start + cd_size])


def wanted(members: list[Member], subjects: set[str]) -> list[tuple[str, str, Member]]:
    chosen: list[tuple[str, str, Member]] = []
    for member in members:
        match = _MEMBER.search(member.name)
        if match is None:
            continue
        subject, level = match.group(1), match.group(2)
        if subject in subjects and level in LEVELS:
            chosen.append((subject, level, member))
    return chosen


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.uta_fetch")
    parser.add_argument(
        "--subjects", required=True, help="Comma-separated ids, for example 04,05"
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--list", action="store_true", help="Print matching videos and exit."
    )
    parser.add_argument(
        "--max-mb",
        type=float,
        default=0,
        help="Skip a video larger than this many megabytes. 0 means no limit.",
    )
    args = parser.parse_args(argv)
    subjects = {
        part.strip().zfill(2) for part in args.subjects.split(",") if part.strip()
    }
    if not subjects:
        print("Name at least one subject.", file=sys.stderr)
        return 2
    catalog: list[tuple[float, str, str, str, str, Member]] = []
    errors: list[str] = []
    for zip_name, file_id in ZIPS:
        try:
            url = _drive_url(file_id)
            size = _file_size(url)
            members = wanted(_zip_members(url, size), subjects)
        except (ValueError, subprocess.CalledProcessError) as exc:
            errors.append(f"{zip_name}: {exc}")
            continue
        for subject, level, member in members:
            catalog.append(
                (
                    member.comp_size / 1_000_000,
                    zip_name,
                    file_id,
                    subject,
                    level,
                    member,
                )
            )
    catalog.sort(key=lambda item: item[0])
    if not catalog:
        print("\n".join(errors), file=sys.stderr)
        print("No alert or drowsy video matched those subjects.", file=sys.stderr)
        return 2
    done = _already(args.out)
    for mebibytes, zip_name, file_id, subject, level, member in catalog:
        print(f"{zip_name} subject {subject} level {level}: {mebibytes:.0f} MB")
        if args.list:
            continue
        if args.max_mb and mebibytes > args.max_mb:
            print(f"skip {subject} level {level}: larger than {args.max_mb:.0f} MB")
            continue
        if (subject, level) in done:
            print(f"skip {subject} level {level}: already in {args.out.name}")
            continue
        saved = False
        for attempt in (1, 2, 3):
            url = _drive_url(file_id)
            try:
                _extract_and_forget(url, member, subject, level, args.out)
            except (zlib.error, subprocess.CalledProcessError, ValueError) as exc:
                print(
                    f"download failed for {subject} level {level}, try {attempt}: {exc}"
                )
                continue
            saved = True
            break
        if saved:
            done.add((subject, level))
    return 0


def _already(destination: Path) -> set[tuple[str, str]]:
    if not destination.is_file():
        return set()
    with destination.open(newline="") as handle:
        return {(row["subject"], row["level"]) for row in csv.DictReader(handle)}


def _extract_and_forget(
    url: str,
    member: Member,
    subject: str,
    level: str,
    destination: Path,
) -> None:
    from ml.uta import samples_from_video

    with tempfile.TemporaryDirectory(prefix="uta-") as tmp:
        video = Path(tmp) / Path(member.name).name
        _materialize(url, member, video)
        rows = minute_rows(samples_from_video(video))
        video.unlink()
    write_rows(destination, subject, level, rows)
    print(f"wrote {len(rows)} rows for {subject} level {level}; video deleted")


def _materialize(url: str, member: Member, dest: Path) -> None:
    header = _range_bytes(url, member.offset, member.offset + 511)
    if header[:4] != b"PK\x03\x04":
        raise ValueError(f"{member.name} is not a zip member")
    name_len, extra_len = struct.unpack_from("<HH", header, 26)
    data_start = member.offset + 30 + name_len + extra_len
    compressed = dest.with_suffix(dest.suffix + ".part")
    _range_to_file(url, data_start, data_start + member.comp_size - 1, compressed)
    try:
        if member.method == 0:
            compressed.replace(dest)
            return
        if member.method != 8:
            raise ValueError(f"{member.name} uses compression {member.method}")
        decoder = zlib.decompressobj(-15)
        with compressed.open("rb") as source, dest.open("wb") as output:
            while chunk := source.read(1 << 20):
                output.write(decoder.decompress(chunk))
            output.write(decoder.flush())
    finally:
        compressed.unlink(missing_ok=True)


def _members(directory: bytes) -> list[Member]:
    members: list[Member] = []
    pos = 0
    while pos + 46 <= len(directory):
        if directory[pos : pos + 4] != b"PK\x01\x02":
            break
        method = struct.unpack_from("<H", directory, pos + 10)[0]
        comp, uncomp, name_len, extra_len, comment_len = struct.unpack_from(
            "<IIHHH", directory, pos + 20
        )
        local_off = struct.unpack_from("<I", directory, pos + 42)[0]
        name = directory[pos + 46 : pos + 46 + name_len].decode("utf-8", "replace")
        extra = directory[pos + 46 + name_len : pos + 46 + name_len + extra_len]
        comp, uncomp, local_off = _zip64(extra, comp, uncomp, local_off)
        members.append(Member(name, method, local_off, comp))
        pos += 46 + name_len + extra_len + comment_len
    return members


def _zip64(extra: bytes, comp: int, uncomp: int, offset: int) -> tuple[int, int, int]:
    cursor = 0
    while cursor + 4 <= len(extra):
        tag, size = struct.unpack_from("<HH", extra, cursor)
        body = extra[cursor + 4 : cursor + 4 + size]
        cursor += 4 + size
        if tag != 1:
            continue
        values: list[int] = []
        body_at = 0
        for field in (uncomp, comp, offset):
            if field == 0xFFFFFFFF:
                values.append(struct.unpack_from("<Q", body, body_at)[0])
                body_at += 8
        index = 0
        if uncomp == 0xFFFFFFFF:
            uncomp = values[index]
            index += 1
        if comp == 0xFFFFFFFF:
            comp = values[index]
            index += 1
        if offset == 0xFFFFFFFF:
            offset = values[index]
    return comp, uncomp, offset


def _drive_url(file_id: str) -> str:
    page = subprocess.check_output(
        [
            "curl",
            "-fsSL",
            "-A",
            "Mozilla/5.0",
            f"https://drive.google.com/uc?export=download&id={file_id}",
        ]
    ).decode("utf-8", "replace")
    confirm = re.search(r'name="confirm" value="([^"]*)"', page)
    uuid = re.search(r'name="uuid" value="([^"]*)"', page)
    if confirm is None or uuid is None:
        raise ValueError(f"Drive did not offer a download for {file_id}")
    return (
        "https://drive.usercontent.google.com/download"
        f"?id={file_id}&export=download&confirm={confirm.group(1)}&uuid={uuid.group(1)}"
    )


def _file_size(url: str) -> int:
    header = subprocess.check_output(
        ["curl", "-sI", "-A", "Mozilla/5.0", "-r", "-1", url]
    ).decode("utf-8", "replace")
    match = re.search(r"content-range: bytes \d+-\d+/(\d+)", header, re.I)
    if match is None:
        raise ValueError("Drive did not report the zip size.")
    return int(match.group(1))


def _zip_members(url: str, file_size: int) -> list[Member]:
    last_error = "The download is not a zip."
    for tail_bytes in (2_000_000, 100_000):
        try:
            tail = _range_bytes(url, file_size - tail_bytes, file_size - 1)
            return central_directory(tail, file_size)
        except ValueError as exc:
            last_error = str(exc)
    raise ValueError(last_error)


def _range_bytes(url: str, start: int, end: int) -> bytes:
    body = subprocess.check_output(
        ["curl", "-fsSL", "-A", "Mozilla/5.0", "-r", f"{start}-{end}", url]
    )
    _reject_quota(body)
    return body


def _range_to_file(url: str, start: int, end: int, dest: Path) -> None:
    expected = end - start + 1
    try:
        _write_pieces(url, start, end, dest, piece=expected)
    except (ValueError, subprocess.CalledProcessError):
        dest.unlink(missing_ok=True)
        _write_pieces(url, start, end, dest, piece=8_000_000)
    got = dest.stat().st_size
    if got != expected:
        dest.unlink(missing_ok=True)
        raise ValueError(f"short download, got {got} of {expected} bytes")


def _write_pieces(url: str, start: int, end: int, dest: Path, piece: int) -> None:
    with dest.open("wb") as output:
        cursor = start
        while cursor <= end:
            stop = min(cursor + piece - 1, end)
            output.write(_range_bytes_limited(url, cursor, stop))
            cursor = stop + 1


def _reject_quota(body: bytes) -> None:
    if body.startswith(b"<!DOCTYPE html>"):
        raise ValueError("Drive download quota exceeded")


def _range_bytes_limited(url: str, start: int, end: int) -> bytes:
    expected = end - start + 1
    body = subprocess.check_output(
        [
            "curl",
            "-fsSL",
            "--connect-timeout",
            "30",
            "--speed-time",
            "90",
            "--speed-limit",
            "20000",
            "-A",
            "Mozilla/5.0",
            "-r",
            f"{start}-{end}",
            url,
        ]
    )
    _reject_quota(body)
    if len(body) != expected:
        raise ValueError(f"short download, got {len(body)} of {expected} bytes")
    return body


if __name__ == "__main__":
    raise SystemExit(main())
