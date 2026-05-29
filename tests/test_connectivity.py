import socket

from tradey.connectors.moomoo_quote import check_opend_reachable
from tradey.models import MoomooConfig


def _config() -> MoomooConfig:
    return MoomooConfig(
        host="127.0.0.1",
        port=11111,
        trade_env="SIMULATE",
        security_firm="FUTU",
        trade_password_plain="secret",
    )


class _DummySocket:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_check_opend_reachable_returns_true_when_socket_connects(monkeypatch) -> None:
    def _ok_connection(addr, timeout):
        return _DummySocket()

    monkeypatch.setattr(socket, "create_connection", _ok_connection)
    assert check_opend_reachable(_config(), timeout_seconds=1.0) is True


def test_check_opend_reachable_returns_false_on_oserror(monkeypatch) -> None:
    def _bad_connection(addr, timeout):
        raise OSError("connection refused")

    monkeypatch.setattr(socket, "create_connection", _bad_connection)
    assert check_opend_reachable(_config(), timeout_seconds=1.0) is False
