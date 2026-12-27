"""A photo sent in chat: the original for the meme, a small copy for the model to look at."""
import base64
import io
from dataclasses import dataclass

from PIL import Image, ImageOps

PREVIEW_SIDE = 768   # enough to understand who is in the photo, and cheap to send to the model


@dataclass
class Photo:
    data: bytes
    media_type: str
    preview: bytes   # JPEG

    @classmethod
    def read(cls, data):
        try:
            with Image.open(io.BytesIO(data)) as im:
                media_type = Image.MIME[im.format]
                im.thumbnail((PREVIEW_SIDE, PREVIEW_SIDE))
                out = io.BytesIO()
                ImageOps.exif_transpose(im).convert("RGB").save(out, "JPEG", quality=85)
        except (OSError, KeyError, ValueError, Image.DecompressionBombError) as e:
            raise ValueError("not a picture") from e
        return cls(data, media_type, out.getvalue())

    def data_uri(self):
        return f"data:{self.media_type};base64,{base64.b64encode(self.data).decode()}"
