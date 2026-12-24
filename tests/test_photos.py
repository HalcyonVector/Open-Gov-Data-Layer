from PIL import Image, ImageDraw

from analysis.photos import cut_out


def picture(backdrop):
    image = Image.new("RGB", (200, 200), backdrop)
    ImageDraw.Draw(image).rectangle((60, 60, 140, 140), fill=(200, 30, 30))
    return image


def test_a_white_backdrop_is_removed_and_the_product_kept():
    image, is_clean = cut_out(picture("white"))
    assert is_clean
    assert image.width < 100
    assert image.getpixel((image.width // 2, image.height // 2)) == (200, 30, 30, 255)


def test_backdrop_inside_a_handle_is_removed():
    photo = picture("white")
    ImageDraw.Draw(photo).rectangle((80, 80, 120, 120), fill="white")
    image, _ = cut_out(photo)
    assert image.getpixel((image.width // 2, image.height // 2))[3] == 0


def test_a_photo_with_a_real_background_stays_whole():
    image, is_clean = cut_out(picture((40, 90, 60)))
    assert not is_clean
    assert image.size == (200, 200)
