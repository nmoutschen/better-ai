"""Inspect task for the BrowseComp-Plus pilot: research-better against no skill on a fixed subset of questions.

    BROWSECOMP_PLUS_DATA=~/better-ai-eval-data/browsecomp-plus uv run inspect eval browsecomp_plus.py --max-samples 6

See `benchmarks/browsecomp-plus/README.md` for the data, the search service and what differs from the benchmark.
`-T queries=` runs some query ids of the subset; `-T condition=` is `no-skill`, `skill` or both.
"""

from inspect_ai import Task, task
from inspect_ai.dataset import MemoryDataset

from skill_evals import browsecomp_plus as bcp
from skill_evals.agent import agent_metadata, claude_code, prepare_sandbox
from skill_evals.cases import parse_conditions
from skill_evals.sandbox import BROWSECOMP_PLUS_COMPOSE


@task
def browsecomp_plus(
    condition: str | list[str] | None = None,
    queries: str | list[str] | None = None,
    model: str = "sonnet",
    judge_model: str | None = None,
    timeout: int = 3600,
) -> Task:
    """Build the pilot: one sample per query of the subset and condition, graded by the benchmark's judge prompt."""
    conditions = parse_conditions(condition or list(bcp.CONDITIONS))
    if unknown := [name for name in conditions if name not in bcp.CONDITIONS]:
        raise ValueError(f"Conditions are {', '.join(bcp.CONDITIONS)}; got {', '.join(unknown)}")
    query_ids = [str(q).strip() for q in (queries.split(",") if isinstance(queries, str) else queries or [])]
    dataset = bcp.samples(conditions, [q for q in query_ids if q])
    # A different model from the agent's, as for every judge here (eval.py, default_judge).
    judge_model = judge_model or ("sonnet" if "opus" in model else "opus")
    return Task(
        dataset=MemoryDataset(dataset, name="browsecomp-plus"),
        setup=prepare_sandbox(bcp.SKILL),
        solver=claude_code(model, timeout, bcp.AGENT_ARGS),
        scorer=bcp.grade_answer(judge_model),
        sandbox=("docker", BROWSECOMP_PLUS_COMPOSE),
        model="none/none",
        metadata={
            "skill": bcp.SKILL,
            "conditions": conditions,
            "judge_model": judge_model,
            "benchmark": "browsecomp-plus",
        }
        | agent_metadata("claude_code", model, bcp.SKILL),
    )
