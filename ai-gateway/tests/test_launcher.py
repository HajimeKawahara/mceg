"""Exercise the installed launcher's user flow without a server or AI request."""

from decimal import Decimal
import os
from types import SimpleNamespace
import warnings

import pytest

import mceg_ai_gateway.__main__ as cli


@pytest.fixture
def startup(monkeypatch, tmp_path):
    configs, listeners = [], []
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(isatty=lambda: False))

    def create(config):
        configs.append(config)
        return SimpleNamespace(state=SimpleNamespace(bootstrap_code="offline-pairing-code"))

    def unexpected_prompt(_):
        pytest.fail("An API key prompt was not expected.")

    monkeypatch.setattr(cli, "create_app", create)
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **options: listeners.append(options))
    monkeypatch.setattr(cli.getpass, "getpass", unexpected_prompt)
    return SimpleNamespace(configs=configs, listeners=listeners)


def test_viewer_and_existing_gateway_share_ledger_but_keep_output_defaults(startup, capsys):
    cli.viewer_main([])
    cli.main([])
    viewer, gateway = startup.configs
    assert viewer.max_output_tokens == 16384
    assert gateway.max_output_tokens == 2048
    assert viewer.ledger_path == gateway.ledger_path
    assert viewer.daily_budget_usd == gateway.daily_budget_usd == Decimal("1")
    assert viewer.monthly_budget_usd == gateway.monthly_budget_usd == Decimal("5")
    assert viewer.api_key is gateway.api_key is None
    assert all(options["host"] == "127.0.0.1" for options in startup.listeners)
    assert 'Open graph JSON' in capsys.readouterr().out


def test_environment_key_never_prompts_or_appears_in_output(startup, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-environment-key")
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    cli.viewer_main(["--port", "8877", "--max-output-tokens", "4096", "--daily-budget", "2"])
    config = startup.configs[0]
    assert config.api_key == "offline-environment-key"
    assert config.port == 8877 and config.max_output_tokens == 4096 and config.daily_budget_usd == 2
    output = capsys.readouterr()
    assert config.api_key not in output.out + output.err + repr(config)


@pytest.mark.parametrize("key", ["offline-prompted-key", ""])
def test_hidden_prompt_keeps_key_in_this_process_only(startup, monkeypatch, capsys, key):
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    prompts = []
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: prompts.append(prompt) or key)
    cli.viewer_main([])
    assert len(prompts) == 1
    assert startup.configs[0].api_key == (key or None)
    assert "OPENAI_API_KEY" not in os.environ
    output = capsys.readouterr()
    assert "offline-prompted-key" not in output.out + output.err
    assert ("AI requests are disabled" in output.out) is (not key)


def test_no_ai_ignores_environment_key_and_skips_prompt(startup, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-unused-key")
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    cli.viewer_main(["--no-ai"])
    assert startup.configs[0].api_key is None
    assert os.environ["OPENAI_API_KEY"] == "offline-unused-key"


def test_key_prompt_never_falls_back_to_echoed_input(startup, monkeypatch, capsys):
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(isatty=lambda: True))

    def cannot_hide(_):
        warnings.warn("Echo-free input is unavailable.", cli.getpass.GetPassWarning)
        pytest.fail("The launcher must stop before getpass's echoed fallback.")

    monkeypatch.setattr(cli.getpass, "getpass", cannot_hide)
    with pytest.raises(SystemExit) as stopped:
        cli.viewer_main([])
    assert stopped.value.code == 2
    assert startup.configs == []
    assert "Cannot hide API key input" in capsys.readouterr().err


@pytest.mark.parametrize("failure", [EOFError, KeyboardInterrupt])
def test_cancelled_key_prompt_does_not_start_a_server(startup, monkeypatch, failure):
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(isatty=lambda: True))

    def cancel(_):
        raise failure()

    monkeypatch.setattr(cli.getpass, "getpass", cancel)
    with pytest.raises(SystemExit) as stopped:
        cli.viewer_main([])
    assert stopped.value.code == 1
    assert startup.configs == []


@pytest.mark.parametrize("option", ["--help", "--version"])
def test_help_and_version_do_not_prompt_or_start_a_server(startup, monkeypatch, option, capsys):
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    with pytest.raises(SystemExit) as stopped:
        cli.viewer_main([option])
    assert stopped.value.code == 0
    assert startup.configs == []
    output = capsys.readouterr().out
    assert ("16384" if option == "--help" else cli.version("mceg-ai-gateway")) in output
