from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import mount_spa


def test_mount_spa_serves_index_and_assets(tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<main>anime app</main>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")

    app = FastAPI()
    mount_spa(app, tmp_path)

    with TestClient(app) as client:
        root = client.get("/")
        nested = client.get("/subscriptions")
        asset = client.get("/assets/app.js")

    assert root.status_code == 200
    assert "anime app" in root.text
    assert nested.status_code == 200
    assert "anime app" in nested.text
    assert asset.status_code == 200
    assert "console.log" in asset.text


def test_mount_spa_does_not_swallow_api_404s(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<main>anime app</main>", encoding="utf-8")

    app = FastAPI()
    mount_spa(app, tmp_path)

    with TestClient(app) as client:
        response = client.get("/api/missing")

    assert response.status_code == 404
    assert response.json() == {"detail": "未找到"}
