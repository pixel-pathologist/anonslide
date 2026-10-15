from pathlib import Path

from pydantic import BaseModel, DirectoryPath, FilePath, computed_field
from tools import SlideModel


class MiraxSlideModel(SlideModel):
    """
    Extends SlideModel to add Mirax file-specific fields:
    sub_dir_path: Path to the sub directory containing .dat files, slidedat.ini and index.dat
    index_dat_path: Path to index.dat file
    slidedat_ini_path: Path to slidedat.ini file
    xml_exists: Flag as to whether the XML file exists or not (for modification)
    xml_file_path: Path to xml file
    """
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
    """Where one associated image (label/macro/thumbnail) is stored.

    Attributes:
        kind:           "label", "macro" or "thumbnail".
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
    dat_path: FilePath
    offset: int
    length: int
    image_format: str
    index_pos_addr: int = 0
    index_size_addr: int = 0
