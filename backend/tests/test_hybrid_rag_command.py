"""Exercise the comparison command without any service."""

import json
import sys

import pytest

from scripts import hybrid_rag


def unexpected(*args, **kwargs):
    raise AssertionError("No service may be opened without RAG")


def run_command(monkeypatch, *options):
    monkeypatch.setattr(hybrid_rag, "document_retriever", unexpected)
    monkeypatch.setattr(hybrid_rag, "local_driver", unexpected)
    monkeypatch.setattr(
        sys, "argv", ["hybrid_rag", "--query", "T1539", "--mode", "no_rag", *options]
    )
    hybrid_rag.main()


def test_no_rag_returns_an_empty_result_without_any_service(monkeypatch, capsys):
    run_command(monkeypatch, "--json")
    result = json.loads(capsys.readouterr().out)
    assert result["mode"] == "no_rag"
    assert result["evidence"] == []


def test_no_rag_summary_says_that_no_evidence_was_found(monkeypatch, capsys):
    run_command(monkeypatch)
    output = capsys.readouterr().out
    assert "Mode no_rag | 0 preuves" in output


@pytest.mark.parametrize("options", [["--top-k", "0"], ["--candidates", "4"]])
def test_no_rag_keeps_the_common_bounds(monkeypatch, options):
    with pytest.raises(SystemExit):
        run_command(monkeypatch, *options)
