----------------------------- MODULE start ------------------------------
(***************************************************************************)
(* How `better.pyz create <unit> --by <agent>` starts a unit when several  *)
(* agents run it at the same time (src/better_ai/records.py `create`,      *)
(* src/better_ai/paths.py, src/better_ai/code/hooks.py).                   *)
(*                                                                         *)
(* The unit is a code-better change whose `code.json` names an architect   *)
(* design folder, the kind that uses every part of `create`: a folder      *)
(* (`logs`), the head and the copy of the design's `spec.jsonl`.            *)
(*                                                                         *)
(* A creator resolves the unit and sees whether it holds a head            *)
(* (`resolve_unit`, then the `holds` check). It checks for `spec.jsonl`    *)
(* (`_has_spec`).                                                           *)
(*  - No head: it makes the unit folder and `logs` (`make_folder`: an      *)
(*    is_dir check, then mkdir), creates the head exclusively               *)
(*    (`create_exclusive`, FileExistsError is busy, exit 4), copies the    *)
(*    spec exclusively.                                                    *)
(*  - A head and no spec (a change started before the copy existed): it   *)
(*    copies the spec exclusively and exits 0 (S15's exception).           *)
(*  - A spec already there: refused, exit 1.                               *)
(* An exception the command does not catch is an internal error, exit 5.  *)
(*                                                                         *)
(* Which unit a creator targets is fixed by its id, as replay.py does:     *)
(*  1..9    the same new unit (unit 1);                                    *)
(*  20..29  the same started unit (unit 2): it holds the folder, `logs`    *)
(*          and a head naming the design, and no `spec.jsonl`.             *)
(*                                                                         *)
(* Each label is one access to shared state. What the model assumes:       *)
(*  A1. O_CREAT|O_EXCL creation is atomic: one of two creators gets        *)
(*      FileExistsError.                                                   *)
(*  A2. The design folder's `spec.jsonl` does not change while `create`    *)
(*      runs, so reading and checking it is local work.                    *)
(* Excl = FALSE removes the safeguard O_EXCL on the head (a plain replace).*)
(* Tolerant = TRUE is the code as it is: mkdir takes a folder that        *)
(* appeared since the check as made, and a spec copy that finds the file   *)
(* is busy (exit 4). FALSE is the code before: both are an internal error. *)
(***************************************************************************)
EXTENDS Integers, FiniteSets, TLC

CONSTANTS Creators, Excl, Tolerant

Target(c) == IF c < 20 THEN 1 ELSE 2
Units == {Target(c) : c \in Creators}
Running == -1

(* --algorithm start
variables
  files = [u \in Units |-> IF u = 2 THEN {"dir", "logs", "head"} ELSE {}],
  headBy = [u \in Units |-> 0],     \* who wrote the unit's head (0: before the run)
  result = [c \in Creators |-> Running],
  created = {};                     \* the creators that printed "created" (exit 0, new unit)

define
  \* S15: of the creators of one unit, at most one reports it created, and the head is the one it wrote.
  OneCreate == /\ \A u \in Units : Cardinality({c \in created : Target(c) = u}) <= 1
               /\ \A c \in created : headBy[Target(c)] = c
  \* S15, S29: a create that loses a race refuses (1) or is busy (4); it never ends in an internal error (5).
  NoBugExit == \A c \in Creators : result[c] # 5
end define;

fair process creator \in Creators
variables existing = FALSE, logsSeen = FALSE;
begin
  CResolve:     existing := "head" \in files[Target(self)];
  CSpecCheck:   if "spec" \in files[Target(self)] then
                  result[self] := 1; goto Done;          \* refused: holds a unit (or a spec and no head)
                elsif existing then
                  goto CSpecCopy;                        \* S15's exception: copy only the spec
                end if;
  CUnitFolder:  files[Target(self)] := files[Target(self)] \cup {"dir"};   \* makedirs(exist_ok=True)
  CFolderCheck: logsSeen := "logs" \in files[Target(self)];
  CFolderMake:  if ~logsSeen then
                  if "logs" \in files[Target(self)] then
                    if ~Tolerant then result[self] := 5; goto Done; end if;  \* mkdir: FileExistsError
                  else
                    files[Target(self)] := files[Target(self)] \cup {"logs"};
                  end if;
                end if;
  CHead:        if Excl /\ "head" \in files[Target(self)] then
                  result[self] := 4; goto Done;          \* busy
                else
                  files[Target(self)] := files[Target(self)] \cup {"head"};
                  headBy[Target(self)] := self;
                end if;
  CSpecCopy:    if "spec" \in files[Target(self)] then
                  result[self] := IF Tolerant THEN 4 ELSE 5; goto Done;
                else
                  files[Target(self)] := files[Target(self)] \cup {"spec"};
                  if existing then result[self] := 0; goto Done; end if;   \* "copied"
                end if;
  CCreated:     result[self] := 0; created := created \cup {self};          \* "created"
end process;
end algorithm; *)
\* BEGIN TRANSLATION
VARIABLES files, headBy, result, created, pc

(* define statement *)
OneCreate == /\ \A u \in Units : Cardinality({c \in created : Target(c) = u}) <= 1
             /\ \A c \in created : headBy[Target(c)] = c

NoBugExit == \A c \in Creators : result[c] # 5

VARIABLES existing, logsSeen

vars == << files, headBy, result, created, pc, existing, logsSeen >>

ProcSet == (Creators)

Init == (* Global variables *)
        /\ files = [u \in Units |-> IF u = 2 THEN {"dir", "logs", "head"} ELSE {}]
        /\ headBy = [u \in Units |-> 0]
        /\ result = [c \in Creators |-> Running]
        /\ created = {}
        (* Process creator *)
        /\ existing = [self \in Creators |-> FALSE]
        /\ logsSeen = [self \in Creators |-> FALSE]
        /\ pc = [self \in ProcSet |-> "CResolve"]

CResolve(self) == /\ pc[self] = "CResolve"
                  /\ existing' = [existing EXCEPT ![self] = "head" \in files[Target(self)]]
                  /\ pc' = [pc EXCEPT ![self] = "CSpecCheck"]
                  /\ UNCHANGED << files, headBy, result, created, logsSeen >>

CSpecCheck(self) == /\ pc[self] = "CSpecCheck"
                    /\ IF "spec" \in files[Target(self)]
                          THEN /\ result' = [result EXCEPT ![self] = 1]
                               /\ pc' = [pc EXCEPT ![self] = "Done"]
                          ELSE /\ IF existing[self]
                                     THEN /\ pc' = [pc EXCEPT ![self] = "CSpecCopy"]
                                     ELSE /\ pc' = [pc EXCEPT ![self] = "CUnitFolder"]
                               /\ UNCHANGED result
                    /\ UNCHANGED << files, headBy, created, existing, logsSeen >>

CUnitFolder(self) == /\ pc[self] = "CUnitFolder"
                     /\ files' = [files EXCEPT ![Target(self)] = files[Target(self)] \cup {"dir"}]
                     /\ pc' = [pc EXCEPT ![self] = "CFolderCheck"]
                     /\ UNCHANGED << headBy, result, created, existing, 
                                     logsSeen >>

CFolderCheck(self) == /\ pc[self] = "CFolderCheck"
                      /\ logsSeen' = [logsSeen EXCEPT ![self] = "logs" \in files[Target(self)]]
                      /\ pc' = [pc EXCEPT ![self] = "CFolderMake"]
                      /\ UNCHANGED << files, headBy, result, created, existing >>

CFolderMake(self) == /\ pc[self] = "CFolderMake"
                     /\ IF ~logsSeen[self]
                           THEN /\ IF "logs" \in files[Target(self)]
                                      THEN /\ IF ~Tolerant
                                                 THEN /\ result' = [result EXCEPT ![self] = 5]
                                                      /\ pc' = [pc EXCEPT ![self] = "Done"]
                                                 ELSE /\ pc' = [pc EXCEPT ![self] = "CHead"]
                                                      /\ UNCHANGED result
                                           /\ files' = files
                                      ELSE /\ files' = [files EXCEPT ![Target(self)] = files[Target(self)] \cup {"logs"}]
                                           /\ pc' = [pc EXCEPT ![self] = "CHead"]
                                           /\ UNCHANGED result
                           ELSE /\ pc' = [pc EXCEPT ![self] = "CHead"]
                                /\ UNCHANGED << files, result >>
                     /\ UNCHANGED << headBy, created, existing, logsSeen >>

CHead(self) == /\ pc[self] = "CHead"
               /\ IF Excl /\ "head" \in files[Target(self)]
                     THEN /\ result' = [result EXCEPT ![self] = 4]
                          /\ pc' = [pc EXCEPT ![self] = "Done"]
                          /\ UNCHANGED << files, headBy >>
                     ELSE /\ files' = [files EXCEPT ![Target(self)] = files[Target(self)] \cup {"head"}]
                          /\ headBy' = [headBy EXCEPT ![Target(self)] = self]
                          /\ pc' = [pc EXCEPT ![self] = "CSpecCopy"]
                          /\ UNCHANGED result
               /\ UNCHANGED << created, existing, logsSeen >>

CSpecCopy(self) == /\ pc[self] = "CSpecCopy"
                   /\ IF "spec" \in files[Target(self)]
                         THEN /\ result' = [result EXCEPT ![self] = IF Tolerant THEN 4 ELSE 5]
                              /\ pc' = [pc EXCEPT ![self] = "Done"]
                              /\ files' = files
                         ELSE /\ files' = [files EXCEPT ![Target(self)] = files[Target(self)] \cup {"spec"}]
                              /\ IF existing[self]
                                    THEN /\ result' = [result EXCEPT ![self] = 0]
                                         /\ pc' = [pc EXCEPT ![self] = "Done"]
                                    ELSE /\ pc' = [pc EXCEPT ![self] = "CCreated"]
                                         /\ UNCHANGED result
                   /\ UNCHANGED << headBy, created, existing, logsSeen >>

CCreated(self) == /\ pc[self] = "CCreated"
                  /\ result' = [result EXCEPT ![self] = 0]
                  /\ created' = (created \cup {self})
                  /\ pc' = [pc EXCEPT ![self] = "Done"]
                  /\ UNCHANGED << files, headBy, existing, logsSeen >>

creator(self) == CResolve(self) \/ CSpecCheck(self) \/ CUnitFolder(self)
                    \/ CFolderCheck(self) \/ CFolderMake(self)
                    \/ CHead(self) \/ CSpecCopy(self) \/ CCreated(self)

(* Allow infinite stuttering to prevent deadlock on termination. *)
Terminating == /\ \A self \in ProcSet: pc[self] = "Done"
               /\ UNCHANGED vars

Next == (\E self \in Creators: creator(self))
           \/ Terminating

Spec == /\ Init /\ [][Next]_vars
        /\ \A self \in Creators : WF_vars(creator(self))

Termination == <>(\A self \in ProcSet: pc[self] = "Done")

\* END TRANSLATION
=============================================================================
