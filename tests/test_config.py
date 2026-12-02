import io
import os

from app import create_app
from openfont.config import LOCAL_HOSTS, Settings, load_dotenv


def test_settings_defaults(tmp_path, monkeypatch):
    for k in ("HOST", "PORT", "DATA_DIR", "OPEN_BROWSER", "MAX_UPLOAD_MB", "ALLOWED_HOSTS"):
        monkeypatch.delenv(k, raising=False)
    s = Settings.from_env(tmp_path)
    assert (s.host, s.port, s.open_browser, s.max_upload_mb) == ("127.0.0.1", 5000, True, 40)
    assert s.data_dir == tmp_path / "data" and s.allowed_hosts == LOCAL_HOSTS


def test_settings_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv("PORT", "8080")
    monkeypatch.setenv("OPEN_BROWSER", "false")
    monkeypatch.setenv("ALLOWED_HOSTS", "localhost, 192.168.1.5")
    s = Settings.from_env(tmp_path)
    assert s.port == 8080 and s.open_browser is False
    assert s.allowed_hosts == {"localhost", "192.168.1.5"}


def test_dotenv_does_not_override_real_env(tmp_path, monkeypatch):
    monkeypatch.setenv("PORT", "9000")
    monkeypatch.delenv("OPENFONT_TEST_KEY", raising=False)
    (tmp_path / ".env").write_text("# comment\nPORT=1234\nOPENFONT_TEST_KEY=\"abc\"\n", "utf-8")
    load_dotenv(tmp_path / ".env")
    assert os.environ["PORT"] == "9000" and os.environ["OPENFONT_TEST_KEY"] == "abc"
    monkeypatch.delenv("OPENFONT_TEST_KEY")


def test_security_headers(tmp_path):
    r = create_app(tmp_path).test_client().get("/")
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["Referrer-Policy"] == "no-referrer"


def test_allowed_hosts_extend_local_check(tmp_path):
    c = create_app(tmp_path, frozenset({"localhost", "192.168.1.5"})).test_client()
    assert c.get("/settings", headers={"Host": "192.168.1.5:5000"}).status_code == 200
    assert c.get("/settings", headers={"Host": "evil.example"}).status_code == 403
    assert create_app(tmp_path, frozenset({"*"})).test_client().get(
        "/settings", headers={"Host": "anything.lan"}).status_code == 200


def test_upload_limit_message_uses_config(tmp_path):
    c = create_app(tmp_path, max_upload_mb=1).test_client()
    r = c.post("/upload", data={"file": (io.BytesIO(b"x" * (2 * 1024 * 1024)), "big.jpg")})
    assert r.status_code == 413 and "1 MB" in r.json["error"]
