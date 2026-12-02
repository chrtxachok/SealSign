import hashlib
from io import BytesIO
from urllib.error import URLError
from urllib.request import Request

import pytest

from sealsign import model_release


@pytest.fixture
def release(monkeypatch):
    assets = {"manifest.json": b'{"ok": true}', "model.pt": b"trusted weights"}
    monkeypatch.setattr(
        model_release,
        "ASSETS",
        {
            name: (asset_id, len(data), hashlib.sha256(data).hexdigest())
            for asset_id, (name, data) in enumerate(assets.items(), start=1)
        },
    )
    return assets


def asset_name(request: str | Request) -> str:
    if isinstance(request, Request):
        url = request.full_url
        assert request.get_header("Accept") == "application/octet-stream"
        return next(
            name
            for name, (asset_id, _, _) in model_release.ASSETS.items()
            if url == f"{model_release.ASSET_API}/{asset_id}"
        )
    return request.rsplit("/", 1)[1]


def test_default_bundle_downloads_once(tmp_path, monkeypatch, release):
    requests = []

    def open_asset(request, *, timeout):
        name = asset_name(request)
        requests.append(name)
        return BytesIO(release[name])

    monkeypatch.setattr(model_release, "urlopen", open_asset)
    bundle = model_release.default_bundle(tmp_path)
    assert {name: (bundle / name).read_bytes() for name in release} == release
    assert model_release.default_bundle(tmp_path) == bundle
    assert requests == list(release)


def test_failed_download_leaves_no_bundle_and_can_retry(tmp_path, monkeypatch, release):
    def invalid_asset(request, *, timeout):
        name = asset_name(request)
        return BytesIO(release[name] if name == "manifest.json" else b"wrong content!")

    monkeypatch.setattr(model_release, "urlopen", invalid_asset)
    with pytest.raises(ValueError, match="SHA-256"):
        model_release.default_bundle(tmp_path)

    assert list((tmp_path / "demo").iterdir()) == []
    monkeypatch.setattr(
        model_release, "urlopen", lambda request, **_: BytesIO(release[asset_name(request)])
    )
    assert (model_release.default_bundle(tmp_path) / "model.pt").read_bytes() == release["model.pt"]


def test_local_bundle_takes_precedence(tmp_path, monkeypatch):
    def fail_download(*args, **kwargs):
        pytest.fail("A local model should not require a connection.")

    monkeypatch.setattr(model_release, "urlopen", fail_download)
    local = tmp_path / "s05-runs" / "bundle-v1"
    local.mkdir(parents=True)
    (local / "manifest.json").touch()
    assert model_release.default_bundle(tmp_path) == local


def test_download_falls_back_to_public_release_link(tmp_path, monkeypatch, release):
    manifest_url = f"{model_release.RELEASE_URL}/manifest.json"
    fallback = []

    def open_asset(request, *, timeout):
        name = asset_name(request)
        if isinstance(request, Request) and name == "manifest.json":
            raise URLError("connection lost")
        if isinstance(request, str):
            fallback.append(request)
        return BytesIO(release[name])

    monkeypatch.setattr(model_release, "urlopen", open_asset)
    bundle = model_release.default_bundle(tmp_path)
    assert (bundle / "model.pt").read_bytes() == release["model.pt"]
    assert fallback == [manifest_url]
