from io import BytesIO
from pathlib import Path

from PIL import Image
from pydantic import ValidationError

from anonslide.labels import make_image_with_info
from anonslide.managers.slide_manager import SlideManager

from . import mirax_ini, mirax_renamer
from .mirax_label_patcher import MiraxLabelPatcher
from .mirax_parser import MiraxParseError, MiraxSlideParser
from .mirax_slide_model import MiraxSlideModel


class MiraxSlideManager(SlideManager):

    slide_format = "mrxs"
    aliases = ("mirax",)

    def __init__(self, **info) -> None:
        if "path" in info:
            self.path = info["path"]
        if "format" in info and info["format"] == self.slide_format:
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
    #TODO: Implement a complete slide info function that returns useful information
        print(self.model.slide_name)

    def anonymize(self, new_slide_name:str, label_info: dict[str, str]) -> None:
        """Implementation of the anonymize function for MIRAX(.mrxs) files

        Args:
            new_slide_name: new file name of the mrxs slide
            label_info: a dictionary of [str, str] containing key value pairs for creation of the slide label
        """

        self._replace_label_with_new_label(info=label_info)
        self._rename_slide_name_in_slidedat(new_slide_name)
        self._rename_files(new_slide_name)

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
                if current_assoc_image is not None:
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
        #TODO: Ensure created image is of the same format as initial image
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
        # from configparser import Error as ConfigError
        # from configparser import RawConfigParser
        #
        # dat = RawConfigParser()
        # try:
        #     # use utf-8-sig to strip the byte order mark written by the scanner
        #     with open(
        #         self.model.slidedat_ini_path, mode="r+", encoding="utf-8-sig"
        #     ) as ini_file:
        #         dat.read_file(ini_file)
        #         dat.set("GENERAL", "SLIDE_NAME", new_name)
        #         dat.get("GENERAL", "SLIDE_NAME")
        # except (OSError, ConfigError) as err:
        #     raise MiraxParseError(
        #         f"Could not read the ini file {self.model.slidedat_ini_path}: {err}"
        #     ) from err

        ## Incomplete = get MissingSectionHeader
        current_name = mirax_ini.get_current_slide_name(self.model.slidedat_ini_path)
        mirax_ini.update_slide_name(self.model.slidedat_ini_path, new_name)
        updated_name = mirax_ini.get_current_slide_name(self.model.slidedat_ini_path)
        print(f"The slide name was updated from {current_name} to {updated_name}")

    def _rename_files(self, new_name:str) -> None:
        """
        String sanitisation of new_name is best handled by the underlying rename_mrxs_files function
        This may be a better approach than handling sanitisation at a higher level because 
        it probably will help with ensuring that sanitisation is handled at time of renaming as different
        file formats may have differing requirements for how and where the name string should be inserted.
        """
        new_name_model = mirax_renamer.rename_mrxs_files(self.model, new_name)
        if new_name_model is not None:
            self.model: MiraxSlideModel = new_name_model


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
