from anonslide.labels import make_image_with_info
from PIL import Image

info = {
    "Number": "UK_1",
    "Block": "TA",
    "Stain": "CD3",
    "Other": "This image is to test if the string can be super duper long and still not cause the image to overflow the boundaries of the set wwidth and size",
    "Other2": "Thisisalinethatisalltogetherandthereforeitcannotbewrappedorbrokenintosmallerwords",
}

WIDTH, HEIGHT = 1258, 1024

# Check that created label is of the specified width and height despite having long words
def test_make_label_with_info():
    image = make_image_with_info(width=WIDTH, height=HEIGHT, info=info)
    assert image.size == (WIDTH, HEIGHT)
