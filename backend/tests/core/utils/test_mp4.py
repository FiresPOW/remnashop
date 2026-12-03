from pathlib import Path

from app.core.utils.mp4 import VideoMeta, read_video_meta, video_meta
from tests.core.utils.mp4_files import (
    H264_HIGH,
    H264_HIGH_10,
    QUARTER_TURN,
    audio_track,
    avc1,
    box,
    mdia,
    mp4,
    tkhd,
    video_track,
)


def test_reads_the_video_track_size_after_the_media_data(tmp_path: Path) -> None:
    file = tmp_path / "v.mp4"
    file.write_bytes(mp4(tkhd(0, 0), tkhd(3840, 2160)))

    assert video_meta(file) == VideoMeta(width=3840, height=2160, duration=24)


def test_a_quarter_turn_swaps_the_shown_size(tmp_path: Path) -> None:
    file = tmp_path / "v.mp4"
    file.write_bytes(mp4(tkhd(1920, 1080, QUARTER_TURN)))

    assert video_meta(file) == VideoMeta(width=1080, height=1920, duration=24)


def test_not_an_mp4(tmp_path: Path) -> None:
    file = tmp_path / "v.mp4"
    file.write_bytes(b"\x00\x00\x00\x02junk")

    assert video_meta(file) is None


def test_reads_the_codec_and_h264_profile_of_the_video_track() -> None:
    meta = read_video_meta(mp4(video_track(1280, 714, avc1(H264_HIGH_10))))

    assert meta == VideoMeta(
        width=1280, height=714, duration=24, codec="avc1", avc_profile=H264_HIGH_10
    )


def test_a_sound_track_is_seen_wherever_it_sits() -> None:
    meta = read_video_meta(mp4(audio_track(), video_track()))

    assert meta is not None
    assert (meta.width, meta.codec, meta.avc_profile) == (1280, "avc1", H264_HIGH)
    assert meta.has_audio


def test_a_codec_other_than_h264_has_no_profile() -> None:
    meta = read_video_meta(mp4(video_track(sample_entry=avc1(kind=b"hvc1"))))

    assert meta is not None
    assert (meta.codec, meta.avc_profile, meta.has_audio) == ("hvc1", None, False)


def test_not_an_mp4_in_memory() -> None:
    assert read_video_meta(b"GIF89a-body") is None


def test_the_codec_comes_from_the_video_track_after_a_subtitle_track() -> None:
    subtitles = tkhd(1280, 720) + mdia(b"sbtl", box(b"tx3g", bytes(40)))
    meta = read_video_meta(mp4(subtitles, video_track()))

    assert meta is not None
    assert (meta.codec, meta.avc_profile) == ("avc1", H264_HIGH)


def test_an_empty_avcc_has_no_profile() -> None:
    entry = box(b"avc1", bytes(78) + box(b"avcC", b"") + box(b"btrt", bytes([0, 100]) + bytes(10)))
    meta = read_video_meta(mp4(video_track(sample_entry=entry)))

    assert meta is not None
    assert (meta.codec, meta.avc_profile) == ("avc1", None)
