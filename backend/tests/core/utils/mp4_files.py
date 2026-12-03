import struct
from typing import Final

_IDENTITY: Final[tuple[int, ...]] = (0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)
QUARTER_TURN: Final[tuple[int, ...]] = (0, 0x10000, 0, -0x10000, 0, 0, 0, 0, 0x40000000)
H264_HIGH: Final[int] = 100
H264_HIGH_10: Final[int] = 110


def box(kind: bytes, payload: bytes) -> bytes:
    return struct.pack(">I4s", 8 + len(payload), kind) + payload


def mvhd(timescale: int, duration: int) -> bytes:
    return box(b"mvhd", bytes(4) + struct.pack(">IIII", 0, 0, timescale, duration) + bytes(80))


def tkhd(width: int, height: int, matrix: tuple[int, ...] = _IDENTITY) -> bytes:
    payload = bytes(24) + bytes(16) + struct.pack(">9i", *matrix)
    return box(b"tkhd", payload + struct.pack(">II", width << 16, height << 16))


def mdia(handler: bytes, sample_entry: bytes = b"") -> bytes:
    hdlr = box(b"hdlr", bytes(8) + handler + bytes(13))
    stsd = box(b"stsd", bytes(4) + struct.pack(">I", 1 if sample_entry else 0) + sample_entry)
    return box(b"mdia", hdlr + box(b"minf", box(b"stbl", stsd)))


def avc1(profile: int = H264_HIGH, kind: bytes = b"avc1") -> bytes:
    """A visual sample entry; an H.264 one carries the profile in its avcC."""
    avcc = box(b"avcC", bytes([1, profile, 0, 31, 0xFF, 0xE0, 0]))
    return box(kind, bytes(78) + (avcc if kind in (b"avc1", b"avc3") else b""))


def video_track(width: int = 1280, height: int = 720, sample_entry: bytes = b"") -> bytes:
    return tkhd(width, height) + mdia(b"vide", sample_entry or avc1())


def audio_track() -> bytes:
    return tkhd(0, 0) + mdia(b"soun", box(b"mp4a", bytes(28)))


def mp4(*tracks: bytes, duration: int = 2350) -> bytes:
    moov = box(b"moov", mvhd(100, duration) + b"".join(box(b"trak", t) for t in tracks))
    # moov after the media data, as most encoders write it
    return box(b"ftyp", b"isom" + bytes(4)) + box(b"mdat", bytes(64)) + moov
