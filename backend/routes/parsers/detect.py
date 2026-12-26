import io
import zipfile

from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

from routes.canonical import ParsedActivity
from routes.parsers.fit import parse_fit
from routes.parsers.gpx import parse_gpx
from routes.parsers.tcx import parse_tcx

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 25 * 1024 * 1024

UNSUPPORTED_MESSAGE = (
    "Este archivo no es una ruta válida. "
    "Sube un GPX, FIT, TCX o un ZIP con uno de ellos."
)
TOO_LARGE_MESSAGE = "El archivo es demasiado grande. El límite es 25 MB."
MULTIPLE_MESSAGE = (
    "El ZIP contiene varias actividades. "
    "Sube un solo archivo de actividad."
)

_ZIP_SIGNATURES = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
_ACTIVITY_FORMATS = ("gpx", "fit", "tcx")


class UnsupportedActivityFile(ValueError):
    """El archivo subido no es una actividad que RunRoute pueda leer."""


def _xml_root_name(content: bytes) -> str | None:
    try:
        root = ET.fromstring(content)
    except (ET.ParseError, DefusedXmlException):
        return None
    return root.tag.rsplit("}", 1)[-1]


def _detect_format(content: bytes) -> str | None:
    if content[:4] in _ZIP_SIGNATURES:
        return "zip"
    if len(content) >= 12 and content[8:12] == b".FIT":
        return "fit"
    stripped = content.lstrip(b"\xef\xbb\xbf \t\r\n")
    if stripped.startswith(b"<"):
        root_name = _xml_root_name(content)
        if root_name == "gpx":
            return "gpx"
        if root_name == "TrainingCenterDatabase":
            return "tcx"
    return None


def _parse_detected(content: bytes, file_format: str) -> ParsedActivity:
    if file_format == "gpx":
        return parse_gpx(content)
    if file_format == "fit":
        return parse_fit(content)
    return parse_tcx(content)


def _is_junk_entry(name: str) -> bool:
    parts = name.split("/")
    return (
        name.startswith("__MACOSX/")
        or parts[-1].startswith(".")
    )


def _read_zip_entry(
    archive: zipfile.ZipFile, info: zipfile.ZipInfo
) -> bytes:
    try:
        with archive.open(info) as entry:
            content = entry.read(MAX_UNCOMPRESSED_BYTES + 1)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError) as error:
        raise UnsupportedActivityFile(UNSUPPORTED_MESSAGE) from error
    if len(content) > MAX_UNCOMPRESSED_BYTES:
        raise UnsupportedActivityFile(TOO_LARGE_MESSAGE)
    return content


def _parse_zip(content: bytes) -> ParsedActivity:
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as error:
        raise UnsupportedActivityFile(UNSUPPORTED_MESSAGE) from error

    with archive:
        infos = [
            info
            for info in archive.infolist()
            if not info.is_dir() and not _is_junk_entry(info.filename)
        ]
        total_size = sum(info.file_size for info in infos)
        if total_size > MAX_UNCOMPRESSED_BYTES:
            raise UnsupportedActivityFile(TOO_LARGE_MESSAGE)

        activities: list[tuple[bytes, str]] = []
        for info in infos:
            entry_content = _read_zip_entry(archive, info)
            entry_format = _detect_format(entry_content)
            if entry_format == "zip":
                raise UnsupportedActivityFile(UNSUPPORTED_MESSAGE)
            if entry_format in _ACTIVITY_FORMATS:
                activities.append((entry_content, entry_format))

    if not activities:
        raise UnsupportedActivityFile(UNSUPPORTED_MESSAGE)
    if len(activities) > 1:
        raise UnsupportedActivityFile(MULTIPLE_MESSAGE)
    entry_content, entry_format = activities[0]
    return _parse_detected(entry_content, entry_format)


def parse_activity(content: bytes) -> ParsedActivity:
    if not content:
        raise UnsupportedActivityFile(UNSUPPORTED_MESSAGE)
    if len(content) > MAX_UPLOAD_BYTES:
        raise UnsupportedActivityFile(TOO_LARGE_MESSAGE)

    file_format = _detect_format(content)
    if file_format is None:
        raise UnsupportedActivityFile(UNSUPPORTED_MESSAGE)
    if file_format == "zip":
        return _parse_zip(content)
    return _parse_detected(content, file_format)