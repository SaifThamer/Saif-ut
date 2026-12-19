# -*- coding: utf-8 -*-
import hashlib
import json
import os

import pytest

from archive_ai import model_pack as mp
from archive_ai import ollama_runtime as rt


def _fake_models(root, model="demo:1b"):
    name, tag = model.split(":")
    blobs = os.path.join(root, "blobs")
    os.makedirs(blobs)
    layers = []
    for content in (b"GGUF weights " * 1000, b"{{ .Prompt }}"):
        h = hashlib.sha256(content).hexdigest()
        with open(os.path.join(blobs, "sha256-" + h), "wb") as f:
            f.write(content)
        layers.append({"digest": "sha256:" + h, "size": len(content)})
    cfg = b'{"model_format":"gguf"}'
    ch = hashlib.sha256(cfg).hexdigest()
    with open(os.path.join(blobs, "sha256-" + ch), "wb") as f:
        f.write(cfg)
    manifest = {"schemaVersion": 2, "config": {"digest": "sha256:" + ch, "size": len(cfg)},
                "layers": layers}
    mpath = mp.manifest_path(root, model)
    os.makedirs(os.path.dirname(mpath))
    with open(mpath, "w") as f:
        json.dump(manifest, f)
    return root


def test_pack_roundtrip(tmp_path):
    src = _fake_models(str(tmp_path / "src"))
    meta = mp.create_pack(src, "demo:1b", str(tmp_path / "pack"), ollama_version="0.0.0")
    assert meta["model"] == "demo:1b" and len(meta["files"]) == 4
    dst = str(tmp_path / "dst")
    assert mp.install_pack(str(tmp_path / "pack"), dst) == "demo:1b"
    assert mp.verify_installed(dst, "demo:1b", deep=True) == (True, None)
    assert mp.verify_installed(dst, "other:1b")[0] is False


def test_tampered_pack_rejected_before_copy(tmp_path):
    src = _fake_models(str(tmp_path / "src"))
    meta = mp.create_pack(src, "demo:1b", str(tmp_path / "pack"))
    blob = next(f["path"] for f in meta["files"] if f["path"].startswith("blobs/")
                and f["size"] > 1000)
    p = os.path.join(str(tmp_path / "pack"), *blob.split("/"))
    data = bytearray(open(p, "rb").read())
    data[5] ^= 1
    open(p, "wb").write(bytes(data))
    dst = str(tmp_path / "dst")
    with pytest.raises(mp.PackError, match="تالف"):
        mp.install_pack(str(tmp_path / "pack"), dst)
    assert not os.path.exists(dst)                    # لم يُنسخ شيء


def test_unsafe_paths_rejected(tmp_path):
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "pack.json").write_text(json.dumps(
        {"format": 1, "model": "x:1", "files": [{"path": "../evil", "sha256": "0", "size": 0}]}))
    with pytest.raises(mp.PackError, match="غير آمن"):
        mp.read_pack(str(pack))
    with pytest.raises(mp.PackError):
        mp.split_name("../x:1")


def test_missing_blob_detected(tmp_path):
    src = _fake_models(str(tmp_path / "src"))
    blob = sorted(os.listdir(os.path.join(src, "blobs")))[0]
    os.remove(os.path.join(src, "blobs", blob))
    assert mp.verify_installed(src, "demo:1b")[0] is False
    with pytest.raises(mp.PackError, match="ناقص"):
        mp.create_pack(src, "demo:1b", str(tmp_path / "pack"))


def test_server_env_is_local_only(monkeypatch, tmp_path):
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy:1")
    env = rt.server_env(11500, str(tmp_path))
    assert env["OLLAMA_HOST"] == "127.0.0.1:11500" and env["OLLAMA_NO_CLOUD"] == "1"
    assert env["OLLAMA_MODELS"] == str(tmp_path) and "HTTPS_PROXY" not in env
    assert os.path.isabs(rt.server_env(1, "rel/models")["OLLAMA_MODELS"])


def test_runtime_missing_binary(tmp_path, monkeypatch):
    monkeypatch.setattr(rt.shutil, "which", lambda name: None)
    r = rt.OllamaRuntime(str(tmp_path), port=1)
    assert r.status() == "missing" and r.ensure_running(timeout=1) is False


def test_bundled_pack_installed_once(tmp_path):
    src = _fake_models(str(tmp_path / "src"))
    base = tmp_path / "app"
    mp.create_pack(src, "demo:1b", str(base / "model_pack"))
    models = str(tmp_path / "models")
    assert rt.install_bundled_pack(str(base), models) == "demo:1b"
    assert rt.install_bundled_pack(str(base), models) is None        # مثبت مسبقاً
    assert rt.install_bundled_pack(str(tmp_path / "none"), models) is None
