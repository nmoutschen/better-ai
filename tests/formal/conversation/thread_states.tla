---------------------------- MODULE thread_states ----------------------------
(***************************************************************************)
(* Every state of `thread`, each with the model's own view of the thread,  *)
(* for tests/test_formal_code_threads.py to run the code's fold on.        *)
(* `view` is kept one event at a time with Step, the fold's own step, and  *)
(* ViewIsFold checks it equals the whole fold, Now, in every state.        *)
(* tests/formal/thread_states.py turns TLC's dump of these states into     *)
(* thread-states.json.gz.                                                  *)
(***************************************************************************)
EXTENDS thread

VARIABLE view

SInit == Init /\ view = Now
SNext == Next /\ view' = IF Len(log') = Len(log) THEN view ELSE Step(view, log'[Len(log')], Len(log'))
SSpec == SInit /\ [][SNext]_<<log, snap, view>>

ViewIsFold == view = Now
=============================================================================
