from io import BytesIO

from PIL import Image, ImageOps

from app.core.errors import ApiError

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 12_000_000


def make_thumbnails(raw: bytes, zoom: int, x: int, y: int, turn: int) -> tuple[bytes, bytes]:
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as probe:
            if probe.width * probe.height > MAX_PIXELS:
                raise ApiError(413, "avatar_pixels", "图片超过 1200 万像素，请缩小后重试。")
            if getattr(probe, "n_frames", 1) != 1:
                raise ApiError(422, "avatar_format", "请选择单帧 JPEG、PNG 或 WebP 图片。")
            probe.verify()
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as source:
            ImageOps.exif_transpose(source, in_place=True)
            rotations = (None, Image.Transpose.ROTATE_270, Image.Transpose.ROTATE_180, Image.Transpose.ROTATE_90)
            image = source.transpose(rotations[turn]) if turn else source
            w, h = image.size
            side = min(w, h) * 100 / zoom
            left, top = (w - side) * x / 100, (h - side) * y / 100
            crop = image.convert("RGBA").resize((192, 192), Image.Resampling.LANCZOS,
                box=(left, top, min(w, left + side), min(h, top + side)))
            # A new canvas drops EXIF, GPS, embedded profiles and other source metadata.
            clean = Image.new("RGB", crop.size, (46, 36, 52))
            clean.paste(crop, mask=crop.getchannel("A"))
    except Image.DecompressionBombError as exc:
        raise ApiError(413, "avatar_pixels", "图片超过 1200 万像素，请缩小后重试。") from exc
    except (OSError, ValueError, SyntaxError) as exc:
        raise ApiError(422, "avatar_format", "图片无法解码，请选择完整的 JPEG、PNG 或 WebP。") from exc

    def encode(size: int) -> bytes:
        output = BytesIO()
        clean.resize((size, size), Image.Resampling.LANCZOS).save(output, "JPEG", quality=90)
        return output.getvalue()
    return encode(96), encode(192)
