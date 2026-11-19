# Opens the associated Slidedat.ini file from a mirax slide and updates the SLIDE_NAME field with the new slide name.

import configparser
from pathlib import Path

from .mirax_slide_model import MiraxSlideModel

TEST_INI_PATH = "/home/nikhil/Projects/anonslide/WSI/1 (Copy 2)/UK_2_A1/Slidedat.ini"


def get_current_slide_name(path: Path) -> str:
    parser = configparser.ConfigParser()
    with open(path, "r", encoding="utf-8-sig") as ini:
        parser.read_file(ini)

    slide_name = parser["GENERAL"]["SLIDE_NAME"]
    return slide_name


def sanitise(name: str) -> str:
    return name.strip().replace(" ", "_").upper()


def update_slide_name(path: Path, new_name: str) -> None:
    parser = configparser.RawConfigParser()
    parser.optionxform = lambda option: option
    with open(path, "r", encoding="utf-8-sig") as ini:
        parser.read_file(ini)

    parser["GENERAL"]["SLIDE_NAME"] = sanitise(new_name)

    # Write the updated ini to file
    with open(path, "w", encoding="utf-8-sig") as ini:
        parser.write(ini)


def main():
    print(get_current_slide_name(Path(TEST_INI_PATH)))
    # update_slide_name(Path(TEST_INI_PATH), new_name="Uk 1 A1")
    # print(get_current_slide_name(Path(TEST_INI_PATH)))


if __name__ == "__main__":
    main()


# TODO: udpate to use MiraxSlideModel and add in E2E rename file functionality. Then add tests
