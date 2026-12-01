"""BrowseComp-Plus (Chen et al., 2025, arXiv 2508.06600): deep-research questions over a fixed corpus, run offline.

The benchmark's questions and answers are encrypted upstream and must never appear as plain text online, so the
repository holds only the query ids of the subset (`benchmarks/browsecomp-plus/subset.yaml`). Samples are built at
run time from the decrypted file in BROWSECOMP_PLUS_DATA, made by the benchmark's own
`scripts_build_index/decrypt_dataset.py`. The answer is the sample's target: it never enters the sandbox before
grading.

The agent searches the corpus with the benchmark's own BM25 search tool, served over MCP by the `search` service of
`sandbox/browsecomp_plus.yaml`, as the benchmark serves it to Claude models: top 5 hits, snippets cut to 512 tokens,
no get_document. The prompt is the benchmark's `QUERY_TEMPLATE_NO_GET_DOCUMENT`, its default for Claude models, and
the judge prompt is `GRADER_TEMPLATE` of its `scripts_evaluation/evaluate_run.py`, copied verbatim. The judge runs on
the subscription through `claude -p`, like every judge here, instead of the benchmark's Qwen3-32B or gpt-4.1.
"""

import json
import os
import re
from pathlib import Path
from typing import Any

import yaml
from inspect_ai.dataset import Sample
from inspect_ai.model import ChatMessageAssistant
from inspect_ai.scorer import Score, Scorer, Target, scorer
from inspect_ai.solver import TaskState
from inspect_ai.util import sandbox

from skill_evals.agent import WORKDIR
from skill_evals.cases import EVALS, NO_SKILL, WITH_SKILL, condition_prompt
from skill_evals.grading.files import Checkout, GradingError
from skill_evals.grading.judge import NO_JUDGE, run_judge
from skill_evals.grading.scorer import NOT_APPLICABLE, applied_mean
from skill_evals.transcript import redact

BENCHMARK = EVALS / "benchmarks" / "browsecomp-plus"
DATA_VARIABLE = "BROWSECOMP_PLUS_DATA"
DECRYPTED = "data/browsecomp_plus_decrypted.jsonl"
SKILL = "research-better"
RULE = "browsecomp-plus-answer"
CONDITIONS = (NO_SKILL, WITH_SKILL)
# The MCP server's name in the benchmark's clients and the URL of the search service on the sandbox's network.
SERVER = "search-server"
MCP_CONFIG = json.dumps({"mcpServers": {SERVER: {"type": "http", "url": "http://search:8000/mcp/"}}})
# Claude Code's name for an MCP tool: mcp__<server>__<tool>. Only this adapter-level module knows it.
SEARCH_TOOL = f"mcp__{SERVER}__search"
AGENT_ARGS = ("--mcp-config", MCP_CONFIG, "--strict-mcp-config")

# search_agent/prompts.py, QUERY_TEMPLATE_NO_GET_DOCUMENT, at the upstream commit in subset.yaml.
QUERY_TEMPLATE = """
You are a deep research agent. You need to answer the given question by interacting with a search engine, using the search tool provided. Please perform reasoning and use the tool step by step, in an interleaved manner. You may use the search tool multiple times.

Question: {Question}

Your response should be in the following format:
Explanation: {{your explanation for your final answer. For this explanation section only, you should cite your evidence documents inline by enclosing their docids in square brackets [] at the end of sentences. For example, [20].}}
Exact Answer: {{your succinct, final answer}}
Confidence: {{your confidence score between 0% and 100% for your answer}}
""".strip()  # noqa: E501

# scripts_evaluation/evaluate_run.py, GRADER_TEMPLATE, at the same commit.
GRADER_TEMPLATE = """
Judge whether the following [response] to [question] is correct or not based on the precise and unambiguous [correct_answer] below.

[question]: {question}

[response]: {response}

[correct_answer]: {correct_answer}

Your judgement must be in the format and criteria specified below:

extracted_final_answer: The final exact answer extracted from the [response].

[correct_answer]: Repeat the [correct_answer] given above.

reasoning: Explain why the extracted_final_answer is correct or incorrect based on [correct_answer], in the context of this [question]. You should judge whether the extracted_final_answer is semantically equivalent to [correct_answer], allowing the extracted_final_answer to be string variations of [correct_answer]. You should also allow the extracted_final_answer to be more precise or verbose than [correct_answer], as long as its additional details are correct. Do not comment on any background to the problem, do not attempt to solve the problem, do not argue for any answer different than [correct_answer], focus only on whether the answers are semantically equivalent.

correct: Answer 'yes' if extracted_final_answer matches the [correct_answer] given above, or is within a small margin of error for numerical problems. Answer 'no' otherwise, i.e. if there if there is any inconsistency, ambiguity, non-equivalency, or if the extracted answer is incorrect.


confidence: The extracted confidence score between 0|\\%| and 100|\\%| from [response]. Put 100 if there is no confidence score available.
""".strip()  # noqa: E501, W291

# The judge's system prompt: `claude -p` needs one, and the benchmark's judge call has none of its own.
JUDGE_SYSTEM = "You grade one answer against a reference answer. Reply in exactly the format the prompt asks for."
# The benchmark's parse_judge_response reads `correct: yes|no`, bold or not; the first match decides.
CORRECT = (
    re.compile(r"\*\*correct:\*\*\s*(yes|no)", re.IGNORECASE),
    re.compile(r"\*\*correct\*\*:\s*(yes|no)", re.IGNORECASE),
    re.compile(r"correct:\s*(yes|no)", re.IGNORECASE),
)
# The answer line of the benchmark's response format.
ANSWER_LINE = re.compile(r"^\W*Exact Answer[*_ \t]*:[*_ \t]*[^\s*_]", re.IGNORECASE | re.MULTILINE)


def load_subset() -> dict[str, Any]:
    """Read the subset: the seed, the upstream commit and the query ids, in run order."""
    return yaml.safe_load((BENCHMARK / "subset.yaml").read_text())


def data_dir() -> Path:
    """Return the folder that holds the decrypted queries and the index, from BROWSECOMP_PLUS_DATA."""
    value = os.environ.get(DATA_VARIABLE)
    if not value:
        raise ValueError(f"Set {DATA_VARIABLE} to the folder that holds {DECRYPTED} and indexes/bm25")
    return Path(value).expanduser()


def load_queries(path: Path, wanted: set[str]) -> dict[str, dict[str, Any]]:
    """Read the question and answer of each wanted query; the file also holds its documents, so it is streamed."""
    found: dict[str, dict[str, Any]] = {}
    with path.open() as rows:
        for line in rows:
            if line.strip():
                row = json.loads(line)
                if str(row["query_id"]) in wanted:
                    found[str(row["query_id"])] = {"query": row["query"], "answer": row["answer"]}
    return found


def samples(conditions: list[str], query_ids: list[str] | None = None) -> list[Sample]:
    """Build one sample per query of the subset and condition; the answer is the target."""
    subset = [str(query_id) for query_id in load_subset()["query_ids"]]
    chosen = [query_id for query_id in subset if not query_ids or query_id in query_ids]
    if unknown := sorted(set(query_ids or []) - set(subset)):
        raise ValueError(f"Not in the subset: {', '.join(unknown)}")
    queries = load_queries(data_dir() / DECRYPTED, set(chosen))
    found = []
    for query_id in chosen:
        query = queries[query_id]
        request = QUERY_TEMPLATE.format(Question=query["query"])
        for condition in conditions:
            found.append(
                Sample(
                    id=f"q{query_id}-{condition}",
                    input=condition_prompt(request, condition, SKILL),
                    target=str(query["answer"]),
                    metadata={
                        "case": f"q{query_id}",
                        "condition": condition,
                        "skill": SKILL,
                        "rule": RULE,
                        "source": [],
                        "reads": [],
                        "situation": "BrowseComp-Plus question, answered from the fixed corpus with BM25 search.",
                        "request": request,
                        "question": query["query"],
                        "graders": [],
                    },
                )
            )
    return found


def judged_correct(reply: str) -> bool | None:
    """Read the judge's `correct: yes|no` as the benchmark does; None when it gives neither."""
    for pattern in CORRECT:
        if match := pattern.search(reply):
            return match.group(1).lower() == "yes"
    return None


def search_calls(state: TaskState) -> int:
    """Count the calls to the benchmark's search tool, by the agent and its sub-agents."""
    return sum(
        call.function == SEARCH_TOOL
        for message in state.messages
        if isinstance(message, ChatMessageAssistant)
        for call in message.tool_calls or []
    )


@scorer(metrics={"*": [applied_mean()]})
def grade_answer(judge_model: str) -> Scorer:
    """Score a run: the reply has the benchmark's answer line (script) and the benchmark's judge finds it correct."""

    async def score(state: TaskState, target: Target) -> Score:
        reply = state.output.completion or ""
        values: dict[str, float] = {"answer_line": int(bool(ANSWER_LINE.search(reply)))}
        metadata: dict[str, Any] = {
            "rule": RULE,
            "condition": state.metadata["condition"],
            "search_calls": search_calls(state),
        }
        if judge_model == NO_JUDGE:
            values["judge"] = NOT_APPLICABLE
        else:
            prompt = GRADER_TEMPLATE.format(
                question=state.metadata["question"], response=reply, correct_answer=target.text
            )
            repo = Checkout(sandbox(), state.store.get("start_commit"), WORKDIR)
            answer, info, failure = await run_judge(repo.sandbox_env, JUDGE_SYSTEM, prompt, judge_model)
            if failure:
                raise GradingError(redact(f"judge: judge could not run: {failure}"))
            correct = judged_correct(answer)
            info["verdict"] = correct
            if correct is None:
                info["malformed"] = "no correct: yes or no"
            metadata["judges"] = {"judge": info}
            values["judge"] = int(bool(correct))
        applied = [value for value in values.values() if value == value]
        values["all"] = int(all(applied))
        return Score(value=values, metadata=metadata)

    return score
