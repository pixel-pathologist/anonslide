from collections.abc import Mapping
from pathlib import Path

from mirax import MiraxAssociatedImage, MiraxLabelPatcher, MiraxSlideModel, MiraxSlideParser
from pydantic import BaseModel, ValidationError

from .slide_manager import SlideManager
from labels import make_image_with_info

class MiraxSlideManager(SlideManager):
    format = "mrxs"

    def __init__(self, **info) -> None:
        if "path" in info:
            self.path = info["path"]
        if "format" in info and info["format"] == self.format:
            self.load_slide(self.path)

    def load_slide(self, path: Path) -> None:
        """
        Use this to initialise the slide model object for this format type
        load function.
        Args:
            self (Any): Description of self.
            path (Path): Path object containing path to slide
        Returns:
            None
        """
        try:
            self.model = MiraxSlideModel(file_path = path, vendor = "MIRAX")
        except ValidationError as err:
            print(f"{err}")
        except ValueError as err:
            print(f"{err}")

    def slide_info(self) -> None:
        print(self.model.slide_name)

    def anonymize(self, info:dict[str,str]) -> None:
        ...

    # Refer to miraxrenamer.py from old lib

    def _check_associated_files(self) -> None:
        """
        checks for the associated files for the mirax slide
        Args:
            self (Any): Description of self.
        Returns:
            None
        """

def main():
    path: Path = Path("/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1.mrxs")
    manager = MiraxSlideManager(path = path, format = "mrxs")
    manager.slide_info()


if __name__ == "__main__":
    main()
