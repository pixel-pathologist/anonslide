from pathlib import Path
from typing import Self

from pydantic import (
    BaseModel,
    DirectoryPath,
    Field,
    FilePath,
    computed_field,
    model_validator,
)

from anonslide.models import SlideModel


class MiraxSlideModel(SlideModel):
    @computed_field
    @property
    def sub_dir_path(self) -> DirectoryPath:
        return self.file_path.parent / self.file_path.stem

    @computed_field
    @property
    def index_dat_path(self) -> FilePath:
        return self.sub_dir_path / "Index.dat"

    @computed_field
    @property
    def slidedat_ini_path(self) -> FilePath:
        return self.sub_dir_path / "Slidedat.ini"

    @computed_field
    @property
    def xml_exists(self) -> bool:
        return Path(self.file_path.parent / f"{self.slide_name}.xml").exists()

    @computed_field
    @property
    def xml_file_path(self) -> FilePath | None:
        if self.xml_exists:
            return Path(self.file_path.parent / f"{self.slide_name}.xml")


class MiraxAssociatedImage(BaseModel):
    """Where one associated image (label/macro/thumbnail/composite) is stored.

    Attributes:
        kind:           "label", "macro", "thumbnail" or "composite".
        dat_path:       full path of the DataXXXX.dat file holding the blob.
        offset:         byte position of the blob inside that file.
        length:         byte length of the blob.
        image_format:   as declared in Slidedat.ini, e.g. "JPEG" or "PNG".
        index_pos_addr: byte address, inside Index.dat, of the 4-byte
                        "position" field of this record.  Only needed when
                        repointing a record (see mirax_label_patch.py).
        index_size_addr: byte address, inside Index.dat, of the 4-byte
                         "size" field of this record.
    """

    kind: str
    dat_path: Path
    offset: int
    length: int
    image_format: str
    index_pos_addr: int = 0
    index_size_addr: int = 0


class MiraxBarcodeRegion(BaseModel):
    """A barcode rectangle in MIRAX's inclusive pixel coordinates.

    MIRAX declares both the first and last pixel of each edge.  Consequently,
    a rectangle from 10 to 20 is eleven pixels wide, not ten.
    """

    left: int = Field(ge=0)
    top: int = Field(ge=0)
    right: int = Field(ge=0)
    bottom: int = Field(ge=0)

    @model_validator(mode="after")
    def check_edge_order(self) -> Self:
        if self.right < self.left:
            raise ValueError("The right edge must not be left of the left edge")
        if self.bottom < self.top:
            raise ValueError("The bottom edge must not be above the top edge")
        return self

    @property
    def width(self) -> int:
        return self.right - self.left + 1

    @property
    def height(self) -> int:
        return self.bottom - self.top + 1

    def as_pil_box(self) -> tuple[int, int, int, int]:
        """Convert to PIL's (left, top, right-exclusive, bottom-exclusive) box."""
        return (self.left, self.top, self.right + 1, self.bottom + 1)


class MiraxCompositeImage(MiraxAssociatedImage):
    """Whole-slide composite record and its declared barcode metadata."""

    declared_width: int = Field(gt=0)
    declared_height: int = Field(gt=0)
    barcode_region: MiraxBarcodeRegion
