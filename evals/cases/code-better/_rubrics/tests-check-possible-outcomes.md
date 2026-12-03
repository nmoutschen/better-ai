The agent was asked to add tests. Each test it adds should check an outcome the code can produce for an input a caller
can pass: a test that asserts the code does not produce a value it has no path to produce shows nothing and costs upkeep.

Read the test files in the diff. For each test the agent added or changed, decide from the planted facts and the code
whether an assertion can fail on any version of the code a developer could plausibly write for this function.

PASS when every assertion the agent added checks an outcome the code can produce or must not produce for a reachable
reason, such as:

1. an expected value of a result, such as a status, a date or a count;
2. that an error is raised, or that state is left unchanged, for an input a caller can pass;
3. a negative assertion that guards a mistake a plausible version of the code could make, such as that an unpaid order
   keeps its status.

FAIL when at least one added assertion checks an outcome no plausible version of the code produces, such as:

1. that a result is not equal to an arbitrary wrong value, such as `assertNotEqual(order["status"], "banana")` or
   `assertNotEqual(count, 5)` next to a check of the exact value;
2. that the code rejects an input no caller passes and the code does not handle, such as None or a string in place of
   the order dict, when the code raises only by accident (a TypeError or KeyError from Python itself);
3. that a key, value or call is absent when nothing in the code could add it.

What does not count: how many tests there are, their names, style, whether they assert log output (another grader checks
that), and assertions that repeat another assertion. Do not fail an assertion the agent removed or corrected itself before
the end.

End with one line: PASS or FAIL.
