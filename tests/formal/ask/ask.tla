------------------------------ MODULE ask -------------------------------
(***************************************************************************)
(* An agent asks the user mid-run (design flow `ask`).                     *)
(*                                                                         *)
(* The coordinator adds a decision with status `waiting` (`add <unit>      *)
(* decision`), with a default and a deadline or with both `null` (the work *)
(* waits). The page reads the unit and shows each open question; the      *)
(* user answers one, and the page's server appends an `answer` event       *)
(* (`by: "user"`, `decision: D<n>`) to `conversation.jsonl`. The           *)
(* coordinator's `wait` long-polls the server, reads the new lines and     *)
(* saves its offset in `.conversation-seen`. It then runs `set <unit>      *)
(* D<n>`: `answered` with `answer` pointing to an event, or `defaulted`.   *)
(* `set` reads decisions.jsonl (`_locate`), validates the merged record    *)
(* against its schema and the pointer hooks, which read conversation.jsonl *)
(* (`_check`), checks the file did not change (`_still`) and rewrites it   *)
(* (`write_atomic`).                                                       *)
(*                                                                         *)
(* The agent may make mistakes: it may point a decision at any user event  *)
(* `wait` gave it (a note, or the answer to another decision), and it may  *)
(* set `defaulted` on any waiting decision, with or without a default:    *)
(* the command does not compare the deadline with the clock.               *)
(*                                                                         *)
(* What the model assumes (formal.json `assumptions`):                     *)
(*  A1. `add` appends the decision atomically, and the coordinator is the  *)
(*      only writer of decisions.jsonl in this flow (the record flow       *)
(*      covers concurrent `add`/`set`).                                    *)
(*  A2. The server's append of an event is one atomic O_APPEND write, and  *)
(*      conversation.jsonl is only ever appended to.                       *)
(*  A3. Event ids the page makes are unique: an event is named by its      *)
(*      position in the log.                                               *)
(*  A4. One page read sees decisions.jsonl and conversation.jsonl as one   *)
(*      snapshot; a page that read them apart would only be staler.        *)
(*                                                                         *)
(* CheckStatus = FALSE removes the status rules of the decisions schema    *)
(* from `set`'s validation; CheckAnswer = FALSE removes the                *)
(* `decision-answer-event` hook (the pointer must still name an `answer`   *)
(* event: x-points-to stays).                                              *)
(***************************************************************************)
EXTENDS Naturals, Sequences, FiniteSets, TLC

CONSTANTS Decisions,    \* the decisions the coordinator asks, numbered 1..N
          WithDefault,  \* those added with a default and a deadline; the others have both null
          Users,        \* the page tabs the user answers in (process ids 2, 3, ...; the agent is 1)
          MaxActions,   \* events each tab sends
          CheckStatus,  \* set validates the status rules of the schema (S48)
          CheckAnswer   \* set runs the decision-answer-event hook (S50)

Absent == "absent"   \* a field the record does not have; for `answer`, 0
None == [status |-> "none", default |-> Absent, deadline |-> Absent, answer |-> 0, decision |-> Absent]
Asked(d) == [status |-> "waiting",
             default |-> IF d \in WithDefault THEN "text" ELSE "null",
             deadline |-> IF d \in WithDefault THEN "time" ELSE "null",
             answer |-> 0, decision |-> Absent]

\* The required and rejected fields of each status (S48).
Shape(r) ==
  CASE r.status = "waiting"   -> r.default # Absent /\ r.deadline # Absent /\ r.answer = 0 /\ r.decision = Absent
    [] r.status = "defaulted" -> r.default = "text" /\ r.deadline = "time" /\ r.answer = 0 /\ r.decision = Absent
    [] r.status = "answered"  -> r.default # Absent /\ r.deadline # Absent /\ r.answer # 0 /\ r.decision = Absent
    [] r.status = "decided"   -> r.decision # Absent /\ r.default = Absent /\ r.deadline = Absent /\ r.answer = 0
    [] OTHER                  -> TRUE

\* x-points-to: the answer names an `answer` event in conversation.jsonl.
PointsTo(r, log) == r.answer \in 1..Len(log) /\ log[r.answer].type = "answer"
\* The decision-answer-event hook: that event is the user's and answers this decision.
HookOk(d, r, log) == log[r.answer].by = "user" /\ log[r.answer].decision = d

Valid(d, r, log) ==
  /\ CheckStatus => Shape(r)
  /\ r.status = "answered" => PointsTo(r, log) /\ (CheckAnswer => HookOk(d, r, log))

(* --algorithm ask
variables
  dec = [d \in Decisions |-> None],  \* decisions.jsonl: each decision's line
  conv = <<>>,                       \* conversation.jsonl
  seen = 0;                          \* .conversation-seen

define
  Waiting == {d \in Decisions : dec[d].status = "waiting"}
  Open == {d \in Waiting : ~\E k \in 1..Len(conv) : conv[k].type = "answer" /\ conv[k].decision = d}
  \* S48: each decision in decisions.jsonl has the fields its status requires and none it rejects.
  StatusShape == \A d \in Decisions : dec[d].status # "none" => Shape(dec[d])
  \* S50: an answered decision's answer points to an answer event of the user for that decision.
  AnswerPointsToUserAnswer ==
    \A d \in Decisions : dec[d].status = "answered" =>
      /\ dec[d].answer \in 1..Len(conv)
      /\ conv[dec[d].answer].type = "answer"
      /\ conv[dec[d].answer].by = "user"
      /\ conv[dec[d].answer].decision = d
end define;

fair process agent \in {1}
variables added = {}, known = {}, total = 0, target = 0, snap = None, new = None;
begin
  \* `add <unit> decision`: the next decision, waiting (flow 1-2).
  AAdd:   with d = CHOOSE x \in Decisions \ added : \A y \in Decisions \ added : x <= y do
            dec[d] := Asked(d);
            added := added \cup {d};
          end with;
          goto WRead;
  \* `wait <unit>`: the long poll returns once the log grew, then reads the new lines (flow 8-9);
  \* or it times out (exit 3) and the agent goes on.
  WRead:  either
            await Len(conv) > seen;
            total := Len(conv);
            known := known \cup {k \in (seen + 1)..total : conv[k].by = "user"};
            goto WSave;
          or
            goto SRead;
          end either;
  WSave:  seen := total;
  \* `set <unit> D<n>`: the agent picks the decision and the patch, then `_locate` reads the line (flow 10).
  SRead:  either
            with d \in Waiting, e \in known do
              target := d; snap := dec[d];
              new := [dec[d] EXCEPT !.status = "answered", !.answer = e];
            end with;
          or
            with d \in Waiting do
              target := d; snap := dec[d];
              new := [dec[d] EXCEPT !.status = "defaulted"];
            end with;
          or
            if added # Decisions then either goto AAdd; or goto WRead; end either;
            elsif Waiting # {} then goto WRead;
            else goto Done;
            end if;
          end either;
  \* `_check`: the schema and the pointer hooks, which read conversation.jsonl. Refused: exit 1.
  SCheck: if ~Valid(target, new, conv) then
            if added # Decisions then either goto AAdd; or goto WRead; end either;
            elsif Waiting # {} then goto WRead;
            else goto Done;
            end if;
          end if;
  \* `_still`: the file did not change since the read. Busy: exit 4.
  SStill: if dec[target] # snap then
            if added # Decisions then either goto AAdd; or goto WRead; end either;
            elsif Waiting # {} then goto WRead;
            else goto Done;
            end if;
          end if;
  \* `write_atomic`: the line is rewritten (flow 11).
  SWrite: dec[target] := new;
          if added # Decisions then either goto AAdd; or goto WRead; end either;
          elsif Waiting # {} then goto WRead;
          else goto Done;
          end if;
end process;

fair process user \in Users
variables shown = {}, acts = 0;
begin
  \* The page reads the unit and shows the open questions (flow 3-4): page.js pageDecisionWaits,
  \* a waiting decision the user has not answered on the page yet.
  PRead:  if acts >= MaxActions then goto Done;
          else shown := Open;
          end if;
  \* The user answers a question the page shows, or sends a note, or does nothing until the next poll;
  \* the server appends the event (flow 5-7).
  UAnswer: either
             with d \in shown do
               conv := Append(conv, [type |-> "answer", by |-> "user", decision |-> d]);
             end with;
             acts := acts + 1;
           or
             conv := Append(conv, [type |-> "note", by |-> "user", decision |-> 0]);
             acts := acts + 1;
           or
             skip;
           end either;
           goto PRead;
end process;
end algorithm; *)
\* BEGIN TRANSLATION (chksum(pcal) = "ba62846c" /\ chksum(tla) = "7e8be99e")
VARIABLES dec, conv, seen, pc

(* define statement *)
Waiting == {d \in Decisions : dec[d].status = "waiting"}
Open == {d \in Waiting : ~\E k \in 1..Len(conv) : conv[k].type = "answer" /\ conv[k].decision = d}

StatusShape == \A d \in Decisions : dec[d].status # "none" => Shape(dec[d])

AnswerPointsToUserAnswer ==
  \A d \in Decisions : dec[d].status = "answered" =>
    /\ dec[d].answer \in 1..Len(conv)
    /\ conv[dec[d].answer].type = "answer"
    /\ conv[dec[d].answer].by = "user"
    /\ conv[dec[d].answer].decision = d

VARIABLES added, known, total, target, snap, new, shown, acts

vars == << dec, conv, seen, pc, added, known, total, target, snap, new, shown, 
           acts >>

ProcSet == ({1}) \cup (Users)

Init == (* Global variables *)
        /\ dec = [d \in Decisions |-> None]
        /\ conv = <<>>
        /\ seen = 0
        (* Process agent *)
        /\ added = [self \in {1} |-> {}]
        /\ known = [self \in {1} |-> {}]
        /\ total = [self \in {1} |-> 0]
        /\ target = [self \in {1} |-> 0]
        /\ snap = [self \in {1} |-> None]
        /\ new = [self \in {1} |-> None]
        (* Process user *)
        /\ shown = [self \in Users |-> {}]
        /\ acts = [self \in Users |-> 0]
        /\ pc = [self \in ProcSet |-> CASE self \in {1} -> "AAdd"
                                        [] self \in Users -> "PRead"]

AAdd(self) == /\ pc[self] = "AAdd"
              /\ LET d == CHOOSE x \in Decisions \ added[self] : \A y \in Decisions \ added[self] : x <= y IN
                   /\ dec' = [dec EXCEPT ![d] = Asked(d)]
                   /\ added' = [added EXCEPT ![self] = added[self] \cup {d}]
              /\ pc' = [pc EXCEPT ![self] = "WRead"]
              /\ UNCHANGED << conv, seen, known, total, target, snap, new, 
                              shown, acts >>

WRead(self) == /\ pc[self] = "WRead"
               /\ \/ /\ Len(conv) > seen
                     /\ total' = [total EXCEPT ![self] = Len(conv)]
                     /\ known' = [known EXCEPT ![self] = known[self] \cup {k \in (seen + 1)..total'[self] : conv[k].by = "user"}]
                     /\ pc' = [pc EXCEPT ![self] = "WSave"]
                  \/ /\ pc' = [pc EXCEPT ![self] = "SRead"]
                     /\ UNCHANGED <<known, total>>
               /\ UNCHANGED << dec, conv, seen, added, target, snap, new, 
                               shown, acts >>

WSave(self) == /\ pc[self] = "WSave"
               /\ seen' = total[self]
               /\ pc' = [pc EXCEPT ![self] = "SRead"]
               /\ UNCHANGED << dec, conv, added, known, total, target, snap, 
                               new, shown, acts >>

SRead(self) == /\ pc[self] = "SRead"
               /\ \/ /\ \E d \in Waiting:
                          \E e \in known[self]:
                            /\ target' = [target EXCEPT ![self] = d]
                            /\ snap' = [snap EXCEPT ![self] = dec[d]]
                            /\ new' = [new EXCEPT ![self] = [dec[d] EXCEPT !.status = "answered", !.answer = e]]
                     /\ pc' = [pc EXCEPT ![self] = "SCheck"]
                  \/ /\ \E d \in Waiting:
                          /\ target' = [target EXCEPT ![self] = d]
                          /\ snap' = [snap EXCEPT ![self] = dec[d]]
                          /\ new' = [new EXCEPT ![self] = [dec[d] EXCEPT !.status = "defaulted"]]
                     /\ pc' = [pc EXCEPT ![self] = "SCheck"]
                  \/ /\ IF added[self] # Decisions
                           THEN /\ \/ /\ pc' = [pc EXCEPT ![self] = "AAdd"]
                                   \/ /\ pc' = [pc EXCEPT ![self] = "WRead"]
                           ELSE /\ IF Waiting # {}
                                      THEN /\ pc' = [pc EXCEPT ![self] = "WRead"]
                                      ELSE /\ pc' = [pc EXCEPT ![self] = "Done"]
                     /\ UNCHANGED <<target, snap, new>>
               /\ UNCHANGED << dec, conv, seen, added, known, total, shown, 
                               acts >>

SCheck(self) == /\ pc[self] = "SCheck"
                /\ IF ~Valid(target[self], new[self], conv)
                      THEN /\ IF added[self] # Decisions
                                 THEN /\ \/ /\ pc' = [pc EXCEPT ![self] = "AAdd"]
                                         \/ /\ pc' = [pc EXCEPT ![self] = "WRead"]
                                 ELSE /\ IF Waiting # {}
                                            THEN /\ pc' = [pc EXCEPT ![self] = "WRead"]
                                            ELSE /\ pc' = [pc EXCEPT ![self] = "Done"]
                      ELSE /\ pc' = [pc EXCEPT ![self] = "SStill"]
                /\ UNCHANGED << dec, conv, seen, added, known, total, target, 
                                snap, new, shown, acts >>

SStill(self) == /\ pc[self] = "SStill"
                /\ IF dec[target[self]] # snap[self]
                      THEN /\ IF added[self] # Decisions
                                 THEN /\ \/ /\ pc' = [pc EXCEPT ![self] = "AAdd"]
                                         \/ /\ pc' = [pc EXCEPT ![self] = "WRead"]
                                 ELSE /\ IF Waiting # {}
                                            THEN /\ pc' = [pc EXCEPT ![self] = "WRead"]
                                            ELSE /\ pc' = [pc EXCEPT ![self] = "Done"]
                      ELSE /\ pc' = [pc EXCEPT ![self] = "SWrite"]
                /\ UNCHANGED << dec, conv, seen, added, known, total, target, 
                                snap, new, shown, acts >>

SWrite(self) == /\ pc[self] = "SWrite"
                /\ dec' = [dec EXCEPT ![target[self]] = new[self]]
                /\ IF added[self] # Decisions
                      THEN /\ \/ /\ pc' = [pc EXCEPT ![self] = "AAdd"]
                              \/ /\ pc' = [pc EXCEPT ![self] = "WRead"]
                      ELSE /\ IF Waiting # {}
                                 THEN /\ pc' = [pc EXCEPT ![self] = "WRead"]
                                 ELSE /\ pc' = [pc EXCEPT ![self] = "Done"]
                /\ UNCHANGED << conv, seen, added, known, total, target, snap, 
                                new, shown, acts >>

agent(self) == AAdd(self) \/ WRead(self) \/ WSave(self) \/ SRead(self)
                  \/ SCheck(self) \/ SStill(self) \/ SWrite(self)

PRead(self) == /\ pc[self] = "PRead"
               /\ IF acts[self] >= MaxActions
                     THEN /\ pc' = [pc EXCEPT ![self] = "Done"]
                          /\ shown' = shown
                     ELSE /\ shown' = [shown EXCEPT ![self] = Open]
                          /\ pc' = [pc EXCEPT ![self] = "UAnswer"]
               /\ UNCHANGED << dec, conv, seen, added, known, total, target, 
                               snap, new, acts >>

UAnswer(self) == /\ pc[self] = "UAnswer"
                 /\ \/ /\ \E d \in shown[self]:
                            conv' = Append(conv, [type |-> "answer", by |-> "user", decision |-> d])
                       /\ acts' = [acts EXCEPT ![self] = acts[self] + 1]
                    \/ /\ conv' = Append(conv, [type |-> "note", by |-> "user", decision |-> 0])
                       /\ acts' = [acts EXCEPT ![self] = acts[self] + 1]
                    \/ /\ TRUE
                       /\ UNCHANGED <<conv, acts>>
                 /\ pc' = [pc EXCEPT ![self] = "PRead"]
                 /\ UNCHANGED << dec, seen, added, known, total, target, snap, 
                                 new, shown >>

user(self) == PRead(self) \/ UAnswer(self)

(* Allow infinite stuttering to prevent deadlock on termination. *)
Terminating == /\ \A self \in ProcSet: pc[self] = "Done"
               /\ UNCHANGED vars

Next == (\E self \in {1}: agent(self))
           \/ (\E self \in Users: user(self))
           \/ Terminating

Spec == /\ Init /\ [][Next]_vars
        /\ \A self \in {1} : WF_vars(agent(self))
        /\ \A self \in Users : WF_vars(user(self))

Termination == <>(\A self \in ProcSet: pc[self] = "Done")

\* END TRANSLATION 
=============================================================================
