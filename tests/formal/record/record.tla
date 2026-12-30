---------------------------- MODULE record -----------------------------
(***************************************************************************)
(* How `better.pyz add` and `set` write a JSONL record file that several   *)
(* agents share (src/better_ai/records.py).                                *)
(*                                                                         *)
(* An adder reads the file (`_read`), picks the next id (`assign_id`),     *)
(* takes the unit's write lock (`paths.lock_unit`), checks that the        *)
(* file's size and mtime are still the ones it read (`_still`), appends    *)
(* one line (`paths.append_line`) and releases the lock.                   *)
(* A setter reads the file (`_locate`), locks and checks the same way,     *)
(* then replaces the whole file with its edited copy (`write_atomic`).     *)
(* A writer that finds the file changed releases the lock and starts over, *)
(* up to Tries times in all (`_patiently`), then gives up (exit 4).        *)
(*                                                                         *)
(* Each label is one atomic step. What the model assumes of the OS:        *)
(*  A1. `_read` returns a consistent snapshot (it re-reads until the stat  *)
(*      before and after agree).                                           *)
(*  A2. One O_APPEND `write` of a line is atomic; `os.replace` is atomic.  *)
(*  A3. Every write changes the file's (size, mtime_ns), so `stat` is a    *)
(*      counter. On a filesystem with coarse mtime this may not hold.      *)
(* UseLock = FALSE removes the lock, as the code was before it: then a    *)
(* writer can land between another's check and its write.                  *)
(***************************************************************************)
EXTENDS Naturals, Sequences, FiniteSets, TLC

CONSTANTS Adders, Setters, UseLock
\* Setters must be 1..N: setter s edits the record with id s, present at the start.

Tries == 3   \* records.BATCH_TRIES

Ids(f) == {f[k].id : k \in DOMAIN f}
MaxId(f) == IF f = <<>> THEN 0 ELSE CHOOSE m \in Ids(f) : \A n \in Ids(f) : n <= m

(* --algorithm record
variables
  file = [k \in Setters |-> [id |-> k, v |-> 0, by |-> 0]],
  stat = 0,
  lock = FALSE,
  added = {},   \* the records each adder reported as written (exit 0)
  edited = {};  \* the setters that reported their edit as written (exit 0)

define
  \* No two records in the file have the same id.
  UniqueIds == Cardinality(Ids(file)) = Len(file)
  \* A record an adder reported as written is still in the file.
  NoLostRecord == \A r \in added : \E k \in DOMAIN file : file[k] = r
  \* An edit a setter reported as written is still in the file.
  NoLostEdit == \A s \in edited : \E k \in DOMAIN file : file[k].id = s /\ file[k].v = s
end define;

fair process adder \in Adders
variables seen = <<>>, seenStat = 0, rec = [id |-> 0, v |-> 0, by |-> 0], left = Tries;
begin
  ARead:   seen := file; seenStat := stat;
           rec := [id |-> MaxId(seen) + 1, v |-> 0, by |-> self];
  ALock:   if UseLock then await ~lock; lock := TRUE; end if;
  ACheck:  if stat # seenStat then goto ABusy; end if;     \* busy: nothing written
  AAppend: file := Append(file, rec); stat := stat + 1;
           added := added \cup {rec};
  AUnlock: if UseLock then lock := FALSE; end if;
           goto Done;
  ABusy:   if UseLock then lock := FALSE; end if;
           left := left - 1;
           if left > 0 then goto ARead; end if;
end process;

fair process setter \in Setters
variables sseen = <<>>, sseenStat = 0, sleft = Tries;
begin
  SRead:    sseen := file; sseenStat := stat;
  SLock:    if UseLock then await ~lock; lock := TRUE; end if;
  SCheck:   if stat # sseenStat then goto SBusy; end if;    \* busy: nothing written
  SReplace: file := [k \in DOMAIN sseen |->
                       IF sseen[k].id = self THEN [sseen[k] EXCEPT !.v = self] ELSE sseen[k]];
            stat := stat + 1;
            edited := edited \cup {self};
  SUnlock:  if UseLock then lock := FALSE; end if;
            goto Done;
  SBusy:    if UseLock then lock := FALSE; end if;
            sleft := sleft - 1;
            if sleft > 0 then goto SRead; end if;
end process;
end algorithm; *)
\* BEGIN TRANSLATION
VARIABLES file, stat, lock, added, edited, pc

(* define statement *)
UniqueIds == Cardinality(Ids(file)) = Len(file)

NoLostRecord == \A r \in added : \E k \in DOMAIN file : file[k] = r

NoLostEdit == \A s \in edited : \E k \in DOMAIN file : file[k].id = s /\ file[k].v = s

VARIABLES seen, seenStat, rec, left, sseen, sseenStat, sleft

vars == << file, stat, lock, added, edited, pc, seen, seenStat, rec, left, 
           sseen, sseenStat, sleft >>

ProcSet == (Adders) \cup (Setters)

Init == (* Global variables *)
        /\ file = [k \in Setters |-> [id |-> k, v |-> 0, by |-> 0]]
        /\ stat = 0
        /\ lock = FALSE
        /\ added = {}
        /\ edited = {}
        (* Process adder *)
        /\ seen = [self \in Adders |-> <<>>]
        /\ seenStat = [self \in Adders |-> 0]
        /\ rec = [self \in Adders |-> [id |-> 0, v |-> 0, by |-> 0]]
        /\ left = [self \in Adders |-> Tries]
        (* Process setter *)
        /\ sseen = [self \in Setters |-> <<>>]
        /\ sseenStat = [self \in Setters |-> 0]
        /\ sleft = [self \in Setters |-> Tries]
        /\ pc = [self \in ProcSet |-> CASE self \in Adders -> "ARead"
                                        [] self \in Setters -> "SRead"]

ARead(self) == /\ pc[self] = "ARead"
               /\ seen' = [seen EXCEPT ![self] = file]
               /\ seenStat' = [seenStat EXCEPT ![self] = stat]
               /\ rec' = [rec EXCEPT ![self] = [id |-> MaxId(seen'[self]) + 1, v |-> 0, by |-> self]]
               /\ pc' = [pc EXCEPT ![self] = "ALock"]
               /\ UNCHANGED << file, stat, lock, added, edited, left, sseen, 
                               sseenStat, sleft >>

ALock(self) == /\ pc[self] = "ALock"
               /\ IF UseLock
                     THEN /\ ~lock
                          /\ lock' = TRUE
                     ELSE /\ TRUE
                          /\ lock' = lock
               /\ pc' = [pc EXCEPT ![self] = "ACheck"]
               /\ UNCHANGED << file, stat, added, edited, seen, seenStat, rec, 
                               left, sseen, sseenStat, sleft >>

ACheck(self) == /\ pc[self] = "ACheck"
                /\ IF stat # seenStat[self]
                      THEN /\ pc' = [pc EXCEPT ![self] = "ABusy"]
                      ELSE /\ pc' = [pc EXCEPT ![self] = "AAppend"]
                /\ UNCHANGED << file, stat, lock, added, edited, seen, 
                                seenStat, rec, left, sseen, sseenStat, sleft >>

AAppend(self) == /\ pc[self] = "AAppend"
                 /\ file' = Append(file, rec[self])
                 /\ stat' = stat + 1
                 /\ added' = (added \cup {rec[self]})
                 /\ pc' = [pc EXCEPT ![self] = "AUnlock"]
                 /\ UNCHANGED << lock, edited, seen, seenStat, rec, left, 
                                 sseen, sseenStat, sleft >>

AUnlock(self) == /\ pc[self] = "AUnlock"
                 /\ IF UseLock
                       THEN /\ lock' = FALSE
                       ELSE /\ TRUE
                            /\ lock' = lock
                 /\ pc' = [pc EXCEPT ![self] = "Done"]
                 /\ UNCHANGED << file, stat, added, edited, seen, seenStat, 
                                 rec, left, sseen, sseenStat, sleft >>

ABusy(self) == /\ pc[self] = "ABusy"
               /\ IF UseLock
                     THEN /\ lock' = FALSE
                     ELSE /\ TRUE
                          /\ lock' = lock
               /\ left' = [left EXCEPT ![self] = left[self] - 1]
               /\ IF left'[self] > 0
                     THEN /\ pc' = [pc EXCEPT ![self] = "ARead"]
                     ELSE /\ pc' = [pc EXCEPT ![self] = "Done"]
               /\ UNCHANGED << file, stat, added, edited, seen, seenStat, rec, 
                               sseen, sseenStat, sleft >>

adder(self) == ARead(self) \/ ALock(self) \/ ACheck(self) \/ AAppend(self)
                  \/ AUnlock(self) \/ ABusy(self)

SRead(self) == /\ pc[self] = "SRead"
               /\ sseen' = [sseen EXCEPT ![self] = file]
               /\ sseenStat' = [sseenStat EXCEPT ![self] = stat]
               /\ pc' = [pc EXCEPT ![self] = "SLock"]
               /\ UNCHANGED << file, stat, lock, added, edited, seen, seenStat, 
                               rec, left, sleft >>

SLock(self) == /\ pc[self] = "SLock"
               /\ IF UseLock
                     THEN /\ ~lock
                          /\ lock' = TRUE
                     ELSE /\ TRUE
                          /\ lock' = lock
               /\ pc' = [pc EXCEPT ![self] = "SCheck"]
               /\ UNCHANGED << file, stat, added, edited, seen, seenStat, rec, 
                               left, sseen, sseenStat, sleft >>

SCheck(self) == /\ pc[self] = "SCheck"
                /\ IF stat # sseenStat[self]
                      THEN /\ pc' = [pc EXCEPT ![self] = "SBusy"]
                      ELSE /\ pc' = [pc EXCEPT ![self] = "SReplace"]
                /\ UNCHANGED << file, stat, lock, added, edited, seen, 
                                seenStat, rec, left, sseen, sseenStat, sleft >>

SReplace(self) == /\ pc[self] = "SReplace"
                  /\ file' = [k \in DOMAIN sseen[self] |->
                                IF sseen[self][k].id = self THEN [sseen[self][k] EXCEPT !.v = self] ELSE sseen[self][k]]
                  /\ stat' = stat + 1
                  /\ edited' = (edited \cup {self})
                  /\ pc' = [pc EXCEPT ![self] = "SUnlock"]
                  /\ UNCHANGED << lock, added, seen, seenStat, rec, left, 
                                  sseen, sseenStat, sleft >>

SUnlock(self) == /\ pc[self] = "SUnlock"
                 /\ IF UseLock
                       THEN /\ lock' = FALSE
                       ELSE /\ TRUE
                            /\ lock' = lock
                 /\ pc' = [pc EXCEPT ![self] = "Done"]
                 /\ UNCHANGED << file, stat, added, edited, seen, seenStat, 
                                 rec, left, sseen, sseenStat, sleft >>

SBusy(self) == /\ pc[self] = "SBusy"
               /\ IF UseLock
                     THEN /\ lock' = FALSE
                     ELSE /\ TRUE
                          /\ lock' = lock
               /\ sleft' = [sleft EXCEPT ![self] = sleft[self] - 1]
               /\ IF sleft'[self] > 0
                     THEN /\ pc' = [pc EXCEPT ![self] = "SRead"]
                     ELSE /\ pc' = [pc EXCEPT ![self] = "Done"]
               /\ UNCHANGED << file, stat, added, edited, seen, seenStat, rec, 
                               left, sseen, sseenStat >>

setter(self) == SRead(self) \/ SLock(self) \/ SCheck(self)
                   \/ SReplace(self) \/ SUnlock(self) \/ SBusy(self)

(* Allow infinite stuttering to prevent deadlock on termination. *)
Terminating == /\ \A self \in ProcSet: pc[self] = "Done"
               /\ UNCHANGED vars

Next == (\E self \in Adders: adder(self))
           \/ (\E self \in Setters: setter(self))
           \/ Terminating

Spec == /\ Init /\ [][Next]_vars
        /\ \A self \in Adders : WF_vars(adder(self))
        /\ \A self \in Setters : WF_vars(setter(self))

Termination == <>(\A self \in ProcSet: pc[self] = "Done")

\* END TRANSLATION
=============================================================================
