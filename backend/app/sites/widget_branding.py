from base64 import b64decode, b64encode
from binascii import Error
from io import BytesIO

from PIL import Image, UnidentifiedImageError

PNG_PREFIX = "data:image/png;base64,"
MAX_LOGO_DATA_LENGTH = len(PNG_PREFIX) + 96 * 1024
MAX_LOGO_SIDE = 128


def normalize_logo(data):
    error = "Choose a valid logo image and upload it again."
    if not data.startswith(PNG_PREFIX):
        raise ValueError(error)
    try:
        payload = b64decode(data[len(PNG_PREFIX):], validate=True)
        with Image.open(BytesIO(payload), formats=("PNG",)) as image:
            if max(image.size) > MAX_LOGO_SIDE or getattr(image, "is_animated", False):
                raise ValueError(error)
            output = BytesIO()
            clean_image = Image.new("RGBA", image.size)
            clean_image.paste(image.convert("RGBA"))
            clean_image.save(output, format="PNG", optimize=True)
    except (Error, OSError, UnidentifiedImageError, Image.DecompressionBombError, SyntaxError):
        raise ValueError(error) from None

    clean = PNG_PREFIX + b64encode(output.getvalue()).decode("ascii")
    if len(clean) > MAX_LOGO_DATA_LENGTH:
        raise ValueError("The logo is too detailed. Try a simpler image.")
    return clean
