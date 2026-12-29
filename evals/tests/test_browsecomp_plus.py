"""Tests for skill_evals/browsecomp_plus.py: the subset, the samples, and reading the answer and the judge."""

import glob
import json
import shlex
from pathlib import Path

import pytest
import yaml
from inspect_ai.log import EvalConfig, EvalDataset, EvalLog, EvalSample, EvalSpec, write_eval_log
from inspect_ai.model import ChatMessageAssistant, ChatMessageUser
from inspect_ai.scorer import Score
from inspect_ai.tool import ToolCall

from skill_evals import browsecomp_plus as bcp
from tools import report


def test_subset_holds_only_ids_and_matches_priorities() -> None:
    """The committed subset is 25 distinct numeric ids, and the priorities list each once as q<id>."""
    subset = bcp.load_subset()
    ids = subset["query_ids"]
    assert len(ids) == len(set(ids)) == 25 and all(str(i).isdigit() for i in ids)
    priorities = yaml.safe_load((bcp.BENCHMARK / "priorities.yaml").read_text())["categories"]
    assert [case for category in priorities for case in category["cases"]] == [f"q{i}" for i in ids]


def test_samples_put_the_answer_in_the_target_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The prompt is the benchmark's template with the question; the answer is only the target."""
    first = str(bcp.load_subset()["query_ids"][0])
    data = tmp_path / bcp.DECRYPTED
    data.parent.mkdir(parents=True)
    data.write_text(json.dumps({"query_id": first, "query": "Which planted thing?", "answer": "The answer"}) + "\n")
    monkeypatch.setenv(bcp.DATA_VARIABLE, str(tmp_path))
    found = bcp.samples(["no-skill", "skill"], [first])
    assert [sample.id for sample in found] == [f"q{first}-no-skill", f"q{first}-skill"]
    assert found[0].input == bcp.QUERY_TEMPLATE.format(Question="Which planted thing?")
    assert found[1].input.startswith("/research-better You are a deep research agent.")
    assert all(sample.target == "The answer" and "The answer" not in str(sample.input) for sample in found)
    with pytest.raises(ValueError, match="Not in the subset"):
        bcp.samples(["skill"], ["0"])


def test_samples_need_the_data_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without BROWSECOMP_PLUS_DATA the task says what to set."""
    monkeypatch.delenv(bcp.DATA_VARIABLE, raising=False)
    with pytest.raises(ValueError, match=bcp.DATA_VARIABLE):
        bcp.samples(["skill"])


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("extracted_final_answer: x\nreasoning: same\ncorrect: yes\nconfidence: 90%", True),
        ("**correct:** No", False),
        ("**correct**: yes", True),
        ("reasoning: unsure", None),
    ],
)
def test_judged_correct_reads_like_the_benchmark(reply: str, expected: bool | None) -> None:
    """`correct: yes|no`, bold or not, decides; a reply without it gives no verdict."""
    assert bcp.judged_correct(reply) is expected


def test_answer_line_and_search_calls() -> None:
    """The answer line is the benchmark's `Exact Answer:`; search calls count the MCP tool, also in sub-agents."""
    assert bcp.ANSWER_LINE.search("Explanation: x [1]\nExact Answer: Paris\nConfidence: 80%")
    assert bcp.ANSWER_LINE.search("**Exact Answer:** Paris")
    assert not bcp.ANSWER_LINE.search("Exact Answer:\nConfidence: 10%")
    assert not bcp.ANSWER_LINE.search("I could not find it.")
    calls = [
        ToolCall(id=str(n), function=name, arguments={}) for n, name in enumerate([bcp.SEARCH_TOOL] * 2 + ["Bash"])
    ]
    state = type(
        "State", (), {"messages": [ChatMessageUser(content="q"), ChatMessageAssistant(content="", tool_calls=calls)]}
    )
    assert bcp.search_calls(state) == 2


def test_the_readme_report_command_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The README's report command, with the shell's glob expansion, reads a log folder and writes the chart."""
    readme = (bcp.BENCHMARK / "README.md").read_text()
    block = readme.split("## Running")[1].split("```sh\n")[1].split("```")[0].replace("\\\n", " ")
    command = next(line for line in block.splitlines() if "tools.report" in line)
    words = shlex.split(command.split("tools.report")[1])
    evals = bcp.BENCHMARK.parents[1]
    (tmp_path / "benchmarks").symlink_to(evals / "benchmarks")
    logs = tmp_path / "logs" / "browsecomp-plus"
    samples = [
        EvalSample(
            id=f"q{query}-{condition}",
            epoch=1,
            input="x",
            target="y",
            metadata={"case": f"q{query}", "condition": condition},
            scores={"grade_answer": Score(value={"all": 1})},
        )
        for query in bcp.load_subset()["query_ids"]
        for condition in bcp.CONDITIONS
    ]
    spec = EvalSpec(
        created="2026-01-01T00:00:00+00:00",
        task="browsecomp_plus",
        dataset=EvalDataset(),
        model="none/none",
        config=EvalConfig(),
        metadata={"skill": bcp.SKILL, "agent_model": "sonnet"},
    )
    logs.mkdir(parents=True)
    write_eval_log(EvalLog(status="success", eval=spec, samples=samples), str(logs / "a.eval"))
    monkeypatch.chdir(tmp_path)
    argv = [path for word in words for path in (sorted(glob.glob(word)) or [word])]
    assert report.main(argv) == 0
    assert (tmp_path / "chart.svg").read_text().startswith("<svg")
