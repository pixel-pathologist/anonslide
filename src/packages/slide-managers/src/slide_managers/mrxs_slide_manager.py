import configparser
from io import BytesIO
from pathlib import Path

from labels import make_image_with_info
from mirax import MiraxLabelPatcher, MiraxSlideModel, MiraxSlideParser
from mirax.mirax_parser import MiraxParseError
from PIL import Image
from pydantic import ValidationError

from .slide_manager import SlideManager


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
            self.model = MiraxSlideModel(file_path=path, vendor="MIRAX")
        except ValidationError as err:
            print(f"{err}")
        except ValueError as err:
            print(f"{err}")

    def slide_info(self) -> None:
        print(self.model.slide_name)

    def anonymize(self, info: dict[str, str]) -> None:
        self._replace_label_with_new_label(info=info)

    def _replace_label_with_new_label(self, info: dict[str, str]) -> None:
        """
        Private function to open the parser as a context manager,
        get the associated image asked for,
        get the image blob and create a new image with matching dimensions,
        replace the associated image
        """
        image_kind = "label"
        with MiraxSlideParser(self.model) as parser:
            try:
                current_assoc_image = parser.get_associated_image(image_kind)
                print(
                    f"Found existing associated image of type {image_kind} "
                    f"located in file: {current_assoc_image.dat_path} "
                    f"of format {current_assoc_image.image_format}"
                    f"with offset: {current_assoc_image.offset} and length: {current_assoc_image.length}"
                )
            except MiraxParseError as parse_err:
                print(f"{parse_err}")

            blob: bytes = parser.read_image_bytes("label")
            new_image_blob: bytes = self._get_new_label_image(
                current_blob=blob, info=info
            )

            patcher: MiraxLabelPatcher = MiraxLabelPatcher(parser, "label")
            patcher.patch_inplace(new_image_blob)

    def _get_new_label_image(self, current_blob: bytes, info: dict[str, str]) -> bytes:
        """
        Get the blob of the current image,
        Use that to create a PIL image and calculate the required dimensions
        Create a new image
        Save the new image into a bytes array and return the blob
        """
        current_image = Image.open(BytesIO(current_blob))
        print(f"The current image format is {current_image.format}")
        width = current_image.width
        height = current_image.height
        new_image: Image.Image = make_image_with_info(
            width=width, height=height, info=info
        ).convert("RGB")

        image_buffer: BytesIO = BytesIO()
        new_image.save(image_buffer, format="JPEG", quality=85)
        new_blob = image_buffer.getvalue()
        return new_blob

    # Refer to miraxrenamer.py from old lib

    def _check_associated_files(self) -> None:
        """
        checks for the associated files for the mirax slide
        Args:
            self (Any): Description of self.
        Returns:
            None
        """

    def _rename_slide_name_in_slidedat(self, new_name: str) -> None:
        from configparser import RawConfigParser
        from configparser import Error as ConfigError

        dat = RawConfigParser()
        try:
            # use utf-8-sig to strip the byte order mark written by the scanner
            with open(
                self.model.slidedat_ini_path, mode="r+", encoding="utf-8-sig"
            ) as ini_file:
                dat.read_file(ini_file)
                dat.set("GENERAL", "SLIDE_NAME", new_name)
                dat.get("GENERAL", "SLIDE_NAME")
        except (OSError, ConfigError) as err:
            raise MiraxParseError(
                f"Could not read the ini file {self.model.slidedat_ini_path}: {err}"
            ) from err

        ## Incomplete = get MissingSectionHeader


def main():
    path: Path = Path("/home/nikhil/Projects/anonslide/WSI/1/T164-10 A1.mrxs")
    manager = MiraxSlideManager(path=path, format="mrxs")
    manager.slide_info()

    slide_info = {
        "Number": "UK_1",
        "Block": "TA",
        "Stain": "CD3",
    }
    # manager.anonymize(slide_info)
    # manager._rename_slide_name_in_slidedat("UK_1_TA")


if __name__ == "__main__":
    main()
