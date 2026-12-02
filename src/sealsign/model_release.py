"""Fetch the pinned E01 release when the user has no local bundle."""

import hashlib
import logging
from http.client import IncompleteRead
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

ASSET_API = "https://api.github.com/repos/chrtxachok/SealSign/releases/assets"
RELEASE_URL = "https://github.com/chrtxachok/SealSign/releases/download/model-e01-v1"
ASSETS = {
    "manifest.json": (
        822740479,
        3189,
        "e9cce4c025d3e191ce3b0d9941b36ca3149216aa9a2761f8967c5a677220f0a5",
    ),
    "model.pt": (
        822749280,
        5512282,
        "e6948a69a1e4c6055f99db1d0da954b49f25fd122e01052ff2b7e50cba19b27a",
    ),
}
logger = logging.getLogger(__name__)


def _download(destination: Path, asset_id: int, size: int, checksum: str) -> None:
    request = Request(
        f"{ASSET_API}/{asset_id}",
        headers={"Accept": "application/octet-stream", "X-GitHub-Api-Version": "2022-11-28"},
    )
    try:
        with urlopen(request, timeout=30) as response:
            payload = response.read(size + 1)
    except (OSError, IncompleteRead):
        payload = b""
    if len(payload) != size or hashlib.sha256(payload).hexdigest() != checksum:
        try:
            with urlopen(f"{RELEASE_URL}/{destination.name}", timeout=30) as response:
                payload = response.read(size + 1)
        except (OSError, IncompleteRead) as exc:
            raise OSError(
                "Не удалось скачать E01 с GitHub. Проверьте подключение и повторите запуск."
            ) from exc
    if len(payload) != size or hashlib.sha256(payload).hexdigest() != checksum:
        raise ValueError(f"Файл {destination.name} из релиза E01 не прошёл проверку SHA-256.")
    destination.write_bytes(payload)


def default_bundle(artifacts: Path) -> Path:
    local = artifacts / "s05-runs" / "bundle-v1"
    if (local / "manifest.json").is_file():
        return local

    cache = artifacts / "demo" / "model-e01-v1"
    if not cache.exists():
        logger.info("Скачивание модели E01 с GitHub (около 5,5 МБ)…")
        cache.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="model-e01-", dir=cache.parent) as temp:
            bundle = Path(temp) / "bundle"
            bundle.mkdir()
            for filename, asset in ASSETS.items():
                _download(bundle / filename, *asset)
            try:
                bundle.rename(cache)
            except OSError:
                # A concurrent start may have installed the verified bundle first.
                if not cache.is_dir():
                    raise

    manifest = cache / "manifest.json"
    if (
        not manifest.is_file()
        or not (cache / "model.pt").is_file()
        or hashlib.sha256(manifest.read_bytes()).hexdigest() != ASSETS["manifest.json"][2]
    ):
        raise ValueError(f"Повреждён кеш модели E01. Удалите папку {cache} и повторите запуск.")
    return cache
