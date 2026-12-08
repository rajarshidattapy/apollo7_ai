import hashlib
from abc import ABC, abstractmethod
from pathlib import Path
from uuid import UUID, uuid4

from app.config import settings


class ObjectStorage(ABC):
    @abstractmethod
    async def put(self, key: str, data: bytes, content_type: str) -> str:
        ...

    @abstractmethod
    async def get(self, key: str) -> bytes:
        ...

    @abstractmethod
    async def get_signed_url(self, key: str, expires_seconds: int = 3600) -> str:
        ...

    @abstractmethod
    async def delete(self, key: str) -> None:
        ...


class LocalObjectStorage(ObjectStorage):
    def __init__(self, base_path: str) -> None:
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        return self.base_path / key

    async def put(self, key: str, data: bytes, content_type: str) -> str:
        path = self._resolve(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    async def get(self, key: str) -> bytes:
        path = self._resolve(key)
        if not path.is_file():
            raise FileNotFoundError(key)
        return path.read_bytes()

    async def get_signed_url(self, key: str, expires_seconds: int = 3600) -> str:
        return f"file://{self._resolve(key).resolve()}"

    async def delete(self, key: str) -> None:
        path = self._resolve(key)
        if path.exists():
            path.unlink()


def build_storage_key(project_id: UUID, asset_type: str, filename: str) -> str:
    return f"projects/{project_id}/{asset_type}/{uuid4()}_{filename}"


def checksum(data: bytes) -> str:
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def get_storage() -> ObjectStorage:
    return LocalObjectStorage(settings.object_storage_local_path)
