from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from PIL import Image

from apps.warehouse.core.services.settings import (
    LOGO_MAX_UPLOAD_BYTES,
    settings_service,
)
from apps.warehouse.models.settings import GlobalSettings

URL = "/api/v1/settings/logo"
SETTINGS = "/api/v1/settings"


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def client(user) -> Client:
    client = Client()
    client.force_login(user)
    return client


def _image(fmt="PNG", size=(120, 40), name="logo") -> SimpleUploadedFile:
    buffer = BytesIO()
    Image.new("RGB", size, "red").save(buffer, format=fmt)
    return SimpleUploadedFile(
        name, buffer.getvalue(), content_type=f"image/{fmt.lower()}"
    )


def _stored(media_root):
    return [p for p in media_root.rglob("*") if p.is_file()]


def test_no_logo_by_default(client) -> None:
    assert client.get(SETTINGS).json()["data"]["logo_url"] is None
    assert settings_service.get_logo_data_uri() is None


@pytest.mark.parametrize(
    "fmt, extension",
    [("PNG", ".png"), ("JPEG", ".jpg"), ("GIF", ".gif"), ("WEBP", ".webp")],
)
def test_upload_logo_keeps_the_original_file(
    client, media_root, fmt, extension
) -> None:
    response = client.post(URL, {"logo": _image(fmt)})

    assert response.status_code == 200
    url = response.json()["data"]["logo_url"]
    assert url.startswith("/media/logo/") and url.endswith(extension)
    assert client.get(SETTINGS).json()["data"]["logo_url"] == url
    (stored,) = _stored(media_root)
    with Image.open(stored) as img:
        assert img.format == fmt
        assert img.size == (120, 40)  # not resized / re-encoded


def test_new_upload_replaces_the_previous_logo(client, media_root) -> None:
    first = client.post(URL, {"logo": _image("PNG")}).json()["data"]["logo_url"]
    second = client.post(URL, {"logo": _image("JPEG")}).json()["data"]["logo_url"]

    assert first != second
    (stored,) = _stored(media_root)  # the old file is gone
    assert second.endswith(stored.name)


def test_delete_logo(client, media_root) -> None:
    client.post(URL, {"logo": _image()})

    response = client.delete(URL)

    assert response.status_code == 200
    assert response.json()["data"]["logo_url"] is None
    assert _stored(media_root) == []
    assert not GlobalSettings.load().logo


def test_delete_without_logo_is_noop(client) -> None:
    response = client.delete(URL)

    assert response.status_code == 200
    assert response.json()["data"]["logo_url"] is None


@pytest.mark.parametrize(
    "upload",
    [
        SimpleUploadedFile("logo.png", b"not an image", content_type="image/png"),
        SimpleUploadedFile("logo.png", b"", content_type="image/png"),
        SimpleUploadedFile(
            "logo.svg",
            b'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>',
            content_type="image/svg+xml",
        ),
        SimpleUploadedFile(
            "logo.png", b"x" * (LOGO_MAX_UPLOAD_BYTES + 1), content_type="image/png"
        ),
    ],
    ids=["garbage", "empty", "svg", "too-large"],
)
def test_upload_invalid_logo_is_rejected_and_keeps_current(
    client, media_root, upload
) -> None:
    current = client.post(URL, {"logo": _image()}).json()["data"]["logo_url"]

    response = client.post(URL, {"logo": upload})

    assert response.status_code == 400
    assert client.get(SETTINGS).json()["data"]["logo_url"] == current
    assert len(_stored(media_root)) == 1


def test_bmp_is_rejected(client) -> None:
    response = client.post(URL, {"logo": _image("BMP")})

    assert response.status_code == 400


def test_logo_data_uri_matches_the_uploaded_format(client) -> None:
    client.post(URL, {"logo": _image("JPEG")})

    data_uri = settings_service.get_logo_data_uri()
    assert data_uri is not None
    assert data_uri.startswith("data:image/jpeg;base64,")


def test_missing_file_on_disk_does_not_break_documents(client, media_root) -> None:
    client.post(URL, {"logo": _image()})
    for path in _stored(media_root):
        path.unlink()

    assert settings_service.get_logo_data_uri() is None
