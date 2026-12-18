import pytest

from tinvest_devkit.config import Settings, load_settings


def test_load_settings_from_env_file(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.delenv(
        "TINVEST_TOKEN",
        raising=False,
    )
    monkeypatch.delenv(
        "TINVEST_ACCOUNT_ID",
        raising=False,
    )

    env_file = tmp_path / ".env"

    env_file.write_text(
        "TINVEST_TOKEN=test-token\n"
        "TINVEST_ACCOUNT_ID=test-account\n",
        encoding="utf-8",
    )

    settings = load_settings(env_file)

    assert settings.token == "test-token"
    assert settings.account_id == "test-account"


def test_account_id_is_optional(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.delenv(
        "TINVEST_TOKEN",
        raising=False,
    )
    monkeypatch.delenv(
        "TINVEST_ACCOUNT_ID",
        raising=False,
    )

    env_file = tmp_path / ".env"

    env_file.write_text(
        "TINVEST_TOKEN=test-token\n",
        encoding="utf-8",
    )

    settings = load_settings(env_file)

    assert settings.token == "test-token"
    assert settings.account_id is None


def test_account_id_can_be_required(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.delenv(
        "TINVEST_TOKEN",
        raising=False,
    )
    monkeypatch.delenv(
        "TINVEST_ACCOUNT_ID",
        raising=False,
    )

    env_file = tmp_path / ".env"

    env_file.write_text(
        "TINVEST_TOKEN=test-token\n",
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="TINVEST_ACCOUNT_ID is required",
    ):
        load_settings(
            env_file,
            require_account_id=True,
        )


def test_missing_token_is_rejected(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.delenv(
        "TINVEST_TOKEN",
        raising=False,
    )
    monkeypatch.delenv(
        "TINVEST_ACCOUNT_ID",
        raising=False,
    )

    env_file = tmp_path / ".env"
    env_file.write_text(
        "",
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="TINVEST_TOKEN is required",
    ):
        load_settings(env_file)


def test_environment_overrides_env_file(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv(
        "TINVEST_TOKEN",
        "environment-token",
    )
    monkeypatch.setenv(
        "TINVEST_ACCOUNT_ID",
        "environment-account",
    )

    env_file = tmp_path / ".env"

    env_file.write_text(
        "TINVEST_TOKEN=file-token\n"
        "TINVEST_ACCOUNT_ID=file-account\n",
        encoding="utf-8",
    )

    settings = load_settings(env_file)

    assert settings.token == "environment-token"
    assert settings.account_id == "environment-account"


def test_settings_repr_hides_token_and_account_id():
    settings = Settings(token="synthetic-secret-834", account_id="synthetic-account-834")
    for value in (repr(settings), str(settings)):
        assert "synthetic-secret-834" not in value
        assert "synthetic-account-834" not in value
    assert settings.token == "synthetic-secret-834"
    assert settings.account_id == "synthetic-account-834"
    assert settings == Settings("synthetic-secret-834", "synthetic-account-834")


def test_independent_configuration_files(tmp_path, monkeypatch):
    import os
    for key in ("TINVEST_TOKEN", "TINVEST_ACCOUNT_ID", "TDK_TEST_OTHER"):
        monkeypatch.delenv(key, raising=False)
    first, second = tmp_path / "first.env", tmp_path / "second.env"
    first.write_text("TINVEST_TOKEN=first\nTINVEST_ACCOUNT_ID=one\nTDK_TEST_OTHER=x\n", encoding="utf-8")
    second.write_text("TINVEST_TOKEN=second\n", encoding="utf-8")
    before = dict(os.environ)
    assert load_settings(first) == Settings("first", "one")
    assert load_settings(second) == Settings("second")
    assert dict(os.environ) == before


@pytest.mark.parametrize("platform, expected", [("nt", "first"), ("posix", "second")])
def test_file_key_case_policy(tmp_path, monkeypatch, platform, expected):
    import os
    from tinvest_devkit import config
    monkeypatch.delenv("TINVEST_TOKEN", raising=False)
    path = tmp_path / "settings.env"
    path.write_text("tinvest_token=first\nTINVEST_TOKEN=second\nTINVEST_TOKEN=third\n", encoding="utf-8-sig")
    before = dict(os.environ)
    from types import SimpleNamespace
    monkeypatch.setattr(config, "os", SimpleNamespace(name=platform, getenv=os.getenv))
    assert load_settings(path).token == expected
    assert dict(os.environ) == before
    monkeypatch.setenv("TINVEST_TOKEN", "")
    with pytest.raises(ValueError, match="TINVEST_TOKEN is required"):
        load_settings(path)


def test_explicit_legacy_loader(tmp_path, monkeypatch):
    import os
    from tinvest_devkit.config import load_env_file
    monkeypatch.delenv("TINVEST_TOKEN", raising=False)
    path = tmp_path / "settings.env"
    path.write_text("TINVEST_TOKEN=first\nTINVEST_TOKEN=second\n", encoding="utf-8")
    load_env_file(path)
    assert os.environ["TINVEST_TOKEN"] == "first"
    monkeypatch.setenv("TINVEST_TOKEN", "override")
    load_env_file(path)
    assert os.environ["TINVEST_TOKEN"] == "override"
