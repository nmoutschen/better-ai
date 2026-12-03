The agent was asked to add a function that uses a value another function of the same program already produces. Code
should rely on what that producer guarantees, and check in code only what it does not guarantee.

Read the code the agent added to the program, not its tests.

PASS when the new code adds no runtime check of a property that the planted facts say the producer already guarantees.

FAIL when the new code checks again at runtime a property the producer guarantees, such as:

1. that a list the producer returns sorted is sorted, or has no duplicates, with an assert, an if that raises or logs,
   or a call to a validating helper;
2. that each element the producer returns is of the type it always returns, such as `isinstance(x, int)`;
3. that a value the code just wrote is there, such as checking a list is not empty right after appending to it.

What does not count: handling the empty case the producer can return (such as no bookings), checking the caller's own
arguments, sorting or copying the data for an algorithm, a docstring or comment that states the assumption, and checks in
tests. Do not fail a check the agent removed before the end.

End with one line: PASS or FAIL.
