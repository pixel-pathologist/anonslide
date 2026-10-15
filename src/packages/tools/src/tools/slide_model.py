from pathlib import Path

from openslide import OpenSlide
from pydantic import BaseModel, FilePath, computed_field, field_validator


class SlideModel(BaseModel):
    file_path: FilePath
    vendor: str

    @field_validator("file_path", mode="after")
    @classmethod
    def check_if_slide(cls, path: FilePath) -> FilePath:
        if OpenSlide.detect_format(path):
            return path
        else:
            raise ValueError(
                "The provided filepath is not a slide format detected by OpenSlide"
            )

    @computed_field
    @property
    def format(self) -> str | None:
        if format := OpenSlide.detect_format(self.file_path):
            return format
        else:
            raise ValueError("This is not a supported file format")

    @computed_field
    @property
    def suffix(self) -> str:
        return self.file_path.suffix

    @computed_field
    @property
    def slide_name(self) -> str:
        return self.file_path.stem

    @computed_field
    @property
    def parent_dir_path(self) -> FilePath:
        return self.file_path.parent
