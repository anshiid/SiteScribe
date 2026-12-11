import contextlib
import hashlib
import re
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from fastapi import HTTPException, UploadFile

from app.core.config import settings

ALLOWED_TYPES = {".pdf": "pdf", ".docx": "docx", ".txt": "txt", ".md": "txt"}
READ_SIZE = 1024 * 1024
MAX_DOCX_UNCOMPRESSED = 100 * 1024 * 1024


def upload_root() -> Path:
    root = Path(settings.upload_dir)
    root.mkdir(parents=True, exist_ok=True)
    return root


def absolute_path(relative_path: str) -> Path:
    """Resolve a stored path, refusing anything that escapes the upload folder."""
    root = upload_root().resolve()
    path = (root / relative_path).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Stored path is outside the upload folder")
    return path


def delete_file(relative_path: str) -> None:
    with contextlib.suppress(ValueError, OSError):
        absolute_path(relative_path).unlink(missing_ok=True)


def safe_filename(name: str) -> str:
    name = PurePosixPath(name.replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return (name or "upload")[:200]


def detect_kind(filename: str) -> tuple[str, str]:
    suffix = Path(filename).suffix.lower()
    kind = ALLOWED_TYPES.get(suffix)
    if kind is None:
        raise HTTPException(415, "Unsupported file type. Allowed: PDF, DOCX, TXT, MD")
    return suffix, kind


@dataclass
class SavedFile:
    relative_path: str
    size: int
    sha256: str


def _validate_content(path: Path, kind: str) -> None:
    if kind == "pdf":
        with open(path, "rb") as handle:
            if handle.read(5) != b"%PDF-":
                raise HTTPException(415, "This file is not a valid PDF")
    elif kind == "docx":
        try:
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                total = sum(info.file_size for info in archive.infolist())
        except zipfile.BadZipFile:
            raise HTTPException(415, "This file is not a valid Word document") from None
        if "word/document.xml" not in names or total > MAX_DOCX_UNCOMPRESSED:
            raise HTTPException(415, "This file is not a valid Word document")
    else:
        data = path.read_bytes()
        if b"\x00" in data:
            raise HTTPException(415, "This file does not look like a text file")
        try:
            data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(415, "Text files must be UTF-8 encoded") from None


def save_upload(
    upload: UploadFile, workspace_id: int, project_id: int, suffix: str, kind: str
) -> SavedFile:
    relative = Path(str(workspace_id)) / str(project_id) / f"{uuid.uuid4().hex}{suffix}"
    target = upload_root() / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    max_bytes = settings.max_upload_mb * 1024 * 1024
    digest = hashlib.sha256()
    size = 0
    try:
        with open(target, "wb") as out:
            while chunk := upload.file.read(READ_SIZE):
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB")
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise HTTPException(400, "The file is empty")
        _validate_content(target, kind)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return SavedFile(relative.as_posix(), size, digest.hexdigest())
