import io
import os

import pytest
from PIL import Image

from bot.photos import MEME_BYTES, MEME_SIDE, Photo


def encoded(image, format, **options):
    out = io.BytesIO()
    image.save(out, format, **options)
    return out.getvalue()


def test_a_huge_photo_is_made_small_enough_for_the_server():
    noise = Image.frombytes("RGB", (3000, 2000), os.urandom(3000 * 2000 * 3))   # the worst to compress
    original = encoded(noise, "JPEG", quality=97)
    photo = Photo.read(original)
    assert len(original) > 4_000_000 and len(photo.data) <= MEME_BYTES
    assert 4 * len(photo.data_uri()) < 4 * 1024 * 1024   # four of them fit in a request
    assert max(Image.open(io.BytesIO(photo.data)).size) <= MEME_SIDE


def test_a_cut_out_stays_transparent():
    photo = Photo.read(encoded(Image.new("RGBA", (50, 50), (255, 0, 0, 0)), "PNG"))
    assert Image.open(io.BytesIO(photo.data)).convert("RGBA").getpixel((0, 0))[3] == 0


def test_the_photo_is_turned_upright():
    exif = Image.Exif()
    exif[0x0112] = 6   # rotated by the camera
    photo = Photo.read(encoded(Image.new("RGB", (40, 20)), "JPEG", exif=exif))
    assert Image.open(io.BytesIO(photo.data)).size == (20, 40)


def test_not_a_picture():
    with pytest.raises(ValueError):
        Photo.read(b"nope")
