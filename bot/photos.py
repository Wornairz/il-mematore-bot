"""A photo sent in chat: a copy for the meme and a smaller one for the model to look at."""
import base64
import io
from dataclasses import dataclass

from PIL import Image, ImageOps

MEME_SIDE = 1600      # no meme is bigger than this
# The server takes requests of at most 4 MB, and one request can hold several photos.
MEME_BYTES = 700_000
PREVIEW_SIDE = 768    # enough to understand who is in the photo, and cheap to send to the model


def _encode(image, side, format, quality):
    image = image.copy()
    image.thumbnail((side, side))
    out = io.BytesIO()
    image.save(out, format, quality=quality)
    return out.getvalue()


@dataclass
class Photo:
    data: bytes      # WebP, which keeps the transparency of a cut-out
    preview: bytes   # JPEG

    @classmethod
    def read(cls, data):
        try:
            with Image.open(io.BytesIO(data)) as im:
                im.thumbnail((MEME_SIDE, MEME_SIDE))   # before anything else: big photos take a lot of memory
                image = ImageOps.exif_transpose(im)
                image = image.convert("RGBA" if image.has_transparency_data else "RGB")
        except (OSError, ValueError, Image.DecompressionBombError) as e:
            raise ValueError("not a picture") from e
        for side, quality in ((MEME_SIDE, 90), (MEME_SIDE, 75), (1200, 70), (800, 60)):
            meme = _encode(image, side, "WEBP", quality)
            if len(meme) <= MEME_BYTES:
                break
        return cls(meme, _encode(image.convert("RGB"), PREVIEW_SIDE, "JPEG", 85))

    def data_uri(self):
        return f"data:image/webp;base64,{base64.b64encode(self.data).decode()}"
