from typing import Mapping

from slide_manager import SlideManager
from pathlib import Path
from pydantic import BaseModel


class MRXSSlideManager(SlideManager):
    format = "mrxs"

    def __init__(self, **info) -> None:
        if "path" in info.keys():
            self.path = info["path"]
        if "format" in info.keys() and info["format"] == self.format:
            self.load_slide(self.path)

    def load_slide(self, path: Path) -> None:
        """
        Use this to initialise the slide model object for this format typing
        load function.
        Args:
            self (Any): Description of self.
            path (Path): Path object containing path to slide
        Returns:
            None
        """

    # Refer to miraxrenamer.py from old lib

    def _check_associated_files(self) -> None:
        """
        checks for the associated files for the mirax slide
        Args:
            self (Any): Description of self.
        Returns:
            None
        """


class MiraxSlideModel(BaseModel):
    format: str
    vendor: str
    base_slide_path: Path
    file_name: str
    associated_images: Mapping[str, str]
    associated_files: Mapping[str, str]
