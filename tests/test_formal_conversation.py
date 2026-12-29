"""Run the TLA+ models of the conversation thread (tests/formal/conversation/) with TLC.

TLA2TOOLS and TLA_JAVA are read by tests/formal/tlc.py. Without TLA2TOOLS each test is skipped as "not proven": the
models are then not checked, and the skip says so.

Some configs run only on demand: the slow ones, and every config of conversation.tla, which models rules the code has
replaced. BETTER_AI_SLOW_TLA names the models whose on-demand configs run, such as `thread conversation`, or `1` for
all. CI names a model when its files change, and `1` on a manual run.
"""

import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "formal"))

import tlc  # noqa: E402

MODELS = HERE / "formal" / "conversation"
ON_DEMAND = set(os.environ.get("BETTER_AI_SLOW_TLA", "").split())

# config -> (module, invariant its trace must name, or None when the model must pass, run only on demand)
CONFIGS = {
    "as-built-item": ("conversation", "NoLostWrite", True),
    "as-built-agent": ("conversation", "NoDeadThread", True),
    "without-stale-guard-lost": ("conversation", "NoLostWrite", True),
    "without-stale-guard-close": ("conversation", "CloseSticks", True),
    "without-close-any-time": ("conversation", "NoDeadThread", True),
    "fix-item": ("conversation", None, True),
    "fix-agent": ("conversation", None, True),
    "fix-item-larger": ("conversation", None, True),
    "fix-agent-larger": ("conversation", None, True),
    "thread-question": ("thread", None, False),
    "thread-without-stale-guard": ("thread", "NoLostWrite", False),
    "thread-user": ("thread", None, True),
    "thread-report": ("thread", None, True),
}


class FormalConversationTest(unittest.TestCase):
    pass


def make_test(config, module, invariant, on_demand):
    def test(self):
        if reason := tlc.missing():
            self.skipTest(reason)
        if on_demand and not ON_DEMAND & {"1", module}:
            self.skipTest(f"not proven: runs on demand; set BETTER_AI_SLOW_TLA={module} to run it")
        result = tlc.run(MODELS, f"{config}.cfg", module)
        if invariant is None:
            self.assertTrue(result.holds, result.output[-2000:])
        else:
            self.assertEqual(result.violated, invariant, result.output[-2000:])

    test.__name__ = "test_" + config.replace("-", "_")
    return test


for _config, (_module, _invariant, _on_demand) in CONFIGS.items():
    _test = make_test(_config, _module, _invariant, _on_demand)
    setattr(FormalConversationTest, _test.__name__, _test)


class ConfigsTest(unittest.TestCase):
    def test_every_config_file_is_listed(self):
        # states-*.cfg run thread_states.tla, for the fixture tests/test_formal_code_threads.py checks the code with.
        configs = {p.stem for p in MODELS.glob("*.cfg") if not p.stem.startswith("states-")}
        self.assertEqual(configs, set(CONFIGS))


if __name__ == "__main__":
    unittest.main()
