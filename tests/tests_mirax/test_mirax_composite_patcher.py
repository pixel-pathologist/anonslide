import struct
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from anonslide.formats.mirax.mirax_label_patcher import MiraxLabelPatcher
from anonslide.formats.mirax.mirax_slide_model import MiraxAssociatedImage


def _png(color: str = "white", noisy: bool = False) -> bytes:
    image = Image.new("RGB", (8, 8), color)
    if noisy:
        for y in range(8):
            for x in range(8):
                image.putpixel((x, y), (x * 31, y * 29, (x + y) * 17))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


class _Parser:
    def __init__(self, info: MiraxAssociatedImage, index_path: Path) -> None:
        self.info = info
        self.index_path = index_path

    def get_associated_image(self, kind: str) -> MiraxAssociatedImage:
        assert kind == "composite"
        return self.info


def _fixture(
    tmp_path: Path, old_bytes: bytes | None = None
) -> tuple[MiraxLabelPatcher, Path, Path, bytes]:
    old_bytes = old_bytes if old_bytes is not None else _png(noisy=True)
    dat_path = tmp_path / "Data0000.dat"
    dat_path.write_bytes(b"HEAD" + old_bytes + b"TAIL")
    index_path = tmp_path / "Index.dat"
    index_path.write_bytes(b"\x00" * 16)
    info = MiraxAssociatedImage(
        kind="composite",
        dat_path=dat_path,
        offset=4,
        length=len(old_bytes),
        image_format="PNG",
        index_pos_addr=0,
        index_size_addr=4,
    )
    return (
        MiraxLabelPatcher(_Parser(info, index_path), "composite"),
        dat_path,
        index_path,
        old_bytes,
    )


def test_composite_patch_inplace_fully_validates_before_writing(tmp_path):
    patcher, dat_path, index_path, _ = _fixture(tmp_path)
    dat_before = dat_path.read_bytes()
    index_before = index_path.read_bytes()
    invalid_png = b"\x89PNG\r\n\x1a\nnot-a-complete-image"

    with pytest.raises(ValueError, match="complete and decodable"):
        patcher.patch_inplace(invalid_png)

    assert dat_path.read_bytes() == dat_before
    assert index_path.read_bytes() == index_before


def test_composite_patch_rejects_decoded_format_mismatch(tmp_path):
    patcher, dat_path, _, _ = _fixture(tmp_path)
    dat_before = dat_path.read_bytes()
    jpeg = BytesIO()
    Image.new("RGB", (8, 8)).save(jpeg, format="JPEG")

    with pytest.raises(ValueError, match="not the declared PNG"):
        patcher.patch_inplace(jpeg.getvalue())

    assert dat_path.read_bytes() == dat_before


def test_composite_patch_inplace_checks_and_preserves_surrounding_bytes(tmp_path):
    patcher, dat_path, _, old_bytes = _fixture(tmp_path)
    new_bytes = _png("blue")
    assert len(new_bytes) < len(old_bytes)

    patcher.patch_inplace(new_bytes)

    patched = dat_path.read_bytes()
    assert patched[:4] == b"HEAD"
    assert patched[-4:] == b"TAIL"
    record = patched[4 : 4 + len(old_bytes)]
    assert record == new_bytes + b"\x00" * (len(old_bytes) - len(new_bytes))
    with Image.open(BytesIO(record)) as image:
        image.load()
        assert image.format == "PNG"
        assert image.getpixel((0, 0)) == (0, 0, 255)


def test_composite_append_repoints_and_wipes_only_original_record(tmp_path):
    patcher, dat_path, index_path, old_bytes = _fixture(tmp_path)
    original_file_size = dat_path.stat().st_size
    new_bytes = _png("green")

    patcher.patch_append_repoint(new_bytes)

    patched = dat_path.read_bytes()
    assert patched[:4] == b"HEAD"
    assert patched[4 : 4 + len(old_bytes)] == b"\x00" * len(old_bytes)
    assert patched[4 + len(old_bytes) : original_file_size] == b"TAIL"
    assert patched[original_file_size:] == new_bytes
    assert struct.unpack("<ii", index_path.read_bytes()[:8]) == (
        original_file_size,
        len(new_bytes),
    )


def test_composite_append_overflow_is_rejected_before_mutation(tmp_path, monkeypatch):
    patcher, dat_path, index_path, _ = _fixture(tmp_path)
    dat_before = dat_path.read_bytes()
    index_before = index_path.read_bytes()
    real_stat = Path.stat

    def fake_stat(path: Path, *args, **kwargs):
        if path == dat_path:
            return SimpleNamespace(st_size=0x7FFFFFFF)
        return real_stat(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", fake_stat)
    with pytest.raises(ValueError, match="including its end offset"):
        patcher.patch_append_repoint(_png("red"))

    assert dat_path.read_bytes() == dat_before
    assert index_path.read_bytes() == index_before


def test_composite_append_rejects_bad_index_address_before_mutation(tmp_path):
    patcher, dat_path, index_path, old_bytes = _fixture(tmp_path)
    patcher._slide.info.index_pos_addr = 100
    dat_before = dat_path.read_bytes()
    index_before = index_path.read_bytes()

    with pytest.raises(ValueError, match="invalid Index.dat address"):
        patcher.patch_append_repoint(_png("red"))

    assert dat_path.read_bytes() == dat_before
    assert index_path.read_bytes() == index_before
    assert old_bytes in dat_before
