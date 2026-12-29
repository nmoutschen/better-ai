"""Run the TLA+ models of the conversation thread (tests/formal/conversation/) with TLC.

TLA2TOOLS names tla2tools.jar and TLA_JAVA the java to run it (default `java`). Without TLA2TOOLS each test is
skipped as "not proven": the models are then not checked, and the skip says so. The slow configs run only when
BETTER_AI_SLOW_TLA is set.
"""

import os
import sys
import unittest
from pathlib import Path

MODELS = Path(__file__).resolve().parent / "formal" / "conversation"
sys.path.insert(0, str(MODELS.parent))
import tlc  # noqa: E402

SLOW = bool(os.environ.get("BETTER_AI_SLOW_TLA"))

# config -> (module, invariant its trace must name, or None when the model must pass, slow)
CONFIGS = {
    "as-built-item": ("conversation", "NoLostWrite", False),
    "as-built-agent": ("conversation", "NoDeadThread", False),
    "without-stale-guard-lost": ("conversation", "NoLostWrite", False),
    "without-stale-guard-close": ("conversation", "CloseSticks", False),
    "without-close-any-time": ("conversation", "NoDeadThread", False),
    "fix-item": ("conversation", None, False),
    "fix-agent": ("conversation", None, False),
    "fix-item-larger": ("conversation", None, True),
    "fix-agent-larger": ("conversation", None, True),
    "thread-question": ("thread", None, False),
    "thread-without-stale-guard": ("thread", "NoLostWrite", False),
    "thread-user": ("thread", None, True),
    "thread-report": ("thread", None, True),
}


class FormalConversationTest(unittest.TestCase):
    pass


def make_test(config, module, invariant, slow):
    def test(self):
        reason = tlc.missing()
        if reason:
            self.skipTest(reason)
        if slow and not SLOW:
            self.skipTest("not proven: slow model; set BETTER_AI_SLOW_TLA=1 to run it")
        result = tlc.run(MODELS, f"{config}.cfg", module)
        if invariant is None:
            self.assertTrue(result.holds, result.output[-2000:])
        else:
            self.assertEqual(result.violated, invariant, result.output[-2000:])

    test.__name__ = "test_" + config.replace("-", "_")
    return test


for _config, (_module, _invariant, _slow) in CONFIGS.items():
    _test = make_test(_config, _module, _invariant, _slow)
    setattr(FormalConversationTest, _test.__name__, _test)


class ConfigsTest(unittest.TestCase):
    def test_every_config_file_is_listed(self):
        # states-*.cfg run thread_states.tla, for the fixture tests/test_formal_code_threads.py checks the code with.
        configs = {p.stem for p in MODELS.glob("*.cfg") if not p.stem.startswith("states-")}
        self.assertEqual(configs, set(CONFIGS))


if __name__ == "__main__":
    unittest.main()
