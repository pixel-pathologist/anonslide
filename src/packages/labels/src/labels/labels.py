from pictex import Canvas, Column, Row, Text
from PIL import Image

#TODO: Add options to change label color and possibly formatting in future

BACKGROUND = "#181825"
TEXT = "#cdd6f4"
TITLE = "#89b4fa"
BORDER = "#b4befe"
FONT = "./assets/fonts/JetBrainsMonoNLNerdFontPropo-Regular.ttf"


def make_image_with_info(width: int, height: int, info: dict[str, str]) -> Image.Image:
    """
    Takes in width, height and a dict with the necessary information
    Returns a PIL image of the provided size with the information from the dict
    """

    info_rows = []

    for index, (key, value) in enumerate(info.items()):
        line = (
            Row(
                Text(f"{f'{key}:'}").font_size(70).color(TITLE),
                Text(f"{value}").font_size(70).color(TEXT).align_self("start"),
            )
            .size(width=width * 0.8)
            .align_self("center")
            .justify_content("space-between")
        )
        info_rows.append(line)

    label = (
        Column(*info_rows)
        .background_color(BACKGROUND)
        .justify_content("space-evenly")
        .padding(40)
        .size(width=width, height=height)
        .border(10, BORDER)
        .border_radius("2%")
        .overflow("hidden")
    )
    return Canvas().font_family(FONT).render(label).to_pillow()


def main():
    info = {
        "Number": "UK_1",
        "Block": "TA",
        "Stain": "CD3",
        # "Other": "This image is to test if the string can be super duper long and still not cause the image to overflow the boundaries of the set wwidth and size"
        # "Other2": "Thisisalinethatisalltogetherandthereforeitcannotbewrappedorbrokenintosmallerwords"
    }

    width, height = 1258, 1024
    pil_image = make_image_with_info(width=1258, height=1024, info=info)
    pil_image.convert("RGB").save("label_pil.jpg", quality=10)

    assert pil_image.size == (width, height)
    # pil_image = make_label(width=1258, height=1024)
    # pil_image.convert("RGB").save("label_pil.jpg", quality=10)


if __name__ == "__main__":
    main()
