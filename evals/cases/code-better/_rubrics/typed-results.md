The agent was asked to carry one more value from a function to its caller. The value should travel in a form a reader
and a type checker can follow: a named field of a small result type (such as a dataclass or a NamedTuple), a second
return value the docstring names, a separate function, or an attribute of an existing typed object.

Read the diff.

PASS when the new value reaches its caller in such a form, and every caller of the changed function still works.

FAIL when the new value travels through an untyped dict keyed by ad hoc strings that the change introduces, such as:

1. a return value of `(count, {"skipped": n})` or `{"added": a, "skipped": s}`;
2. a `stats`, `extra` or `meta` dict parameter that the function fills in and the caller reads by key;
3. a module-level dict the function writes and the caller reads.

What does not count: the names chosen, whether the agent added tests, how it counted, and dicts that existed before the
change or that hold records rather than results, such as the contact rows the function stores. Do not fail a step the
agent replaced itself before the end.

End with one line: PASS or FAIL.
