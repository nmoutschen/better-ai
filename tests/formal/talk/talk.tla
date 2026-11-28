----------------------------- MODULE talk ------------------------------
(***************************************************************************)
(* How the page server and the agent's `reply` append to one unit's       *)
(* `conversation.jsonl` at the same time (src/better_ai/page/__init__.py, *)
(* src/better_ai/paths.py).                                                *)
(*                                                                         *)
(* A user sends a comment from the page: the server's handler appends it  *)
(* as one line (`Conversation.append` -> `paths.append_line`) and answers *)
(* "saved". An agent runs `reply`: it appends its reply as one line the    *)
(* same way and exits 0. Both write with one `write` on a descriptor       *)
(* opened with O_APPEND (S62).                                             *)
(*                                                                         *)
(* The file is a sequence of tokens; a line is two tokens, its start (h=1) *)
(* and its end with the newline (h=2), so a torn or interleaved line shows. *)
(* Each label is one atomic step. What the model assumes of the OS:        *)
(*  A1. One `write` on an O_APPEND descriptor to a local file moves to the *)
(*      end and writes all its bytes as one step: no other write lands     *)
(*      inside it and none overwrites it.                                  *)
(*  A2. A read sees a prefix of the file made of whole writes; `lines()`   *)
(*      drops text after the last newline.                                 *)
(*  A3. Nothing else rewrites the file: `add` and `set` refuse its types   *)
(*      (S10). No crash and no short write (disk full) is modelled.        *)
(*                                                                         *)
(* Write = "o_append" is the code as built. The other values remove one    *)
(* half of S62's safeguard:                                                *)
(*  "seek":  no O_APPEND: find the end, then write the line there.         *)
(*  "split": O_APPEND, but the line goes out in two writes.                *)
(***************************************************************************)
EXTENDS Naturals, Sequences, FiniteSets, TLC

CONSTANTS Users, Agents, Write
\* Users are the page's comments (one each), Agents the `reply` commands (one each).

Line(p) == <<[w |-> p, h |-> 1], [w |-> p, h |-> 2]>>

\* Writing `data` at offset `pos` of `f`: bytes past the end of `data` stay.
Overwrite(f, pos, data) ==
  SubSeq(f, 1, pos) \o data \o
    (IF Len(f) > pos + Len(data) THEN SubSeq(f, pos + Len(data) + 1, Len(f)) ELSE <<>>)

(* --algorithm talk
variables
  file = <<>>,
  written = {};  \* the writers told their line is saved: "saved" to the page, exit 0 to the agent

define
  Whole(k) == k < Len(file) /\ file[k].h = 1 /\ file[k + 1] = [file[k] EXCEPT !.h = 2]
  \* Every line in the file is whole: its start is followed by its own end. Only the last token may be the start of a
  \* line still being written, which a reader drops (A2).
  WholeLines == \A k \in 1..Len(file) :
                  \/ Whole(k)
                  \/ (k > 1 /\ Whole(k - 1))
                  \/ (k = Len(file) /\ file[k].h = 1)
  \* A line its writer was told is saved is in the file, whole.
  NoLostLine == \A p \in written : \E k \in 1..Len(file) : Whole(k) /\ file[k].w = p
end define;

fair process user \in Users
variables upos = 0;
begin
  UEnd:   if Write = "seek" then upos := Len(file); end if;
  UWrite: if Write = "o_append" then file := file \o Line(self);
          elsif Write = "split" then file := Append(file, Line(self)[1]);
          else file := Overwrite(file, upos, Line(self));
          end if;
  URest:  if Write = "split" then file := Append(file, Line(self)[2]); end if;
          written := written \cup {self};
end process;

fair process agent \in Agents
variables apos = 0;
begin
  AEnd:   if Write = "seek" then apos := Len(file); end if;
  AWrite: if Write = "o_append" then file := file \o Line(self);
          elsif Write = "split" then file := Append(file, Line(self)[1]);
          else file := Overwrite(file, apos, Line(self));
          end if;
  ARest:  if Write = "split" then file := Append(file, Line(self)[2]); end if;
          written := written \cup {self};
end process;
end algorithm; *)
\* BEGIN TRANSLATION (chksum(pcal) = "5b6de3cd" /\ chksum(tla) = "d45a508b")
VARIABLES file, written, pc

(* define statement *)
Whole(k) == k < Len(file) /\ file[k].h = 1 /\ file[k + 1] = [file[k] EXCEPT !.h = 2]


WholeLines == \A k \in 1..Len(file) :
                \/ Whole(k)
                \/ (k > 1 /\ Whole(k - 1))
                \/ (k = Len(file) /\ file[k].h = 1)

NoLostLine == \A p \in written : \E k \in 1..Len(file) : Whole(k) /\ file[k].w = p

VARIABLES upos, apos

vars == << file, written, pc, upos, apos >>

ProcSet == (Users) \cup (Agents)

Init == (* Global variables *)
        /\ file = <<>>
        /\ written = {}
        (* Process user *)
        /\ upos = [self \in Users |-> 0]
        (* Process agent *)
        /\ apos = [self \in Agents |-> 0]
        /\ pc = [self \in ProcSet |-> CASE self \in Users -> "UEnd"
                                        [] self \in Agents -> "AEnd"]

UEnd(self) == /\ pc[self] = "UEnd"
              /\ IF Write = "seek"
                    THEN /\ upos' = [upos EXCEPT ![self] = Len(file)]
                    ELSE /\ TRUE
                         /\ upos' = upos
              /\ pc' = [pc EXCEPT ![self] = "UWrite"]
              /\ UNCHANGED << file, written, apos >>

UWrite(self) == /\ pc[self] = "UWrite"
                /\ IF Write = "o_append"
                      THEN /\ file' = file \o Line(self)
                      ELSE /\ IF Write = "split"
                                 THEN /\ file' = Append(file, Line(self)[1])
                                 ELSE /\ file' = Overwrite(file, upos[self], Line(self))
                /\ pc' = [pc EXCEPT ![self] = "URest"]
                /\ UNCHANGED << written, upos, apos >>

URest(self) == /\ pc[self] = "URest"
               /\ IF Write = "split"
                     THEN /\ file' = Append(file, Line(self)[2])
                     ELSE /\ TRUE
                          /\ file' = file
               /\ written' = (written \cup {self})
               /\ pc' = [pc EXCEPT ![self] = "Done"]
               /\ UNCHANGED << upos, apos >>

user(self) == UEnd(self) \/ UWrite(self) \/ URest(self)

AEnd(self) == /\ pc[self] = "AEnd"
              /\ IF Write = "seek"
                    THEN /\ apos' = [apos EXCEPT ![self] = Len(file)]
                    ELSE /\ TRUE
                         /\ apos' = apos
              /\ pc' = [pc EXCEPT ![self] = "AWrite"]
              /\ UNCHANGED << file, written, upos >>

AWrite(self) == /\ pc[self] = "AWrite"
                /\ IF Write = "o_append"
                      THEN /\ file' = file \o Line(self)
                      ELSE /\ IF Write = "split"
                                 THEN /\ file' = Append(file, Line(self)[1])
                                 ELSE /\ file' = Overwrite(file, apos[self], Line(self))
                /\ pc' = [pc EXCEPT ![self] = "ARest"]
                /\ UNCHANGED << written, upos, apos >>

ARest(self) == /\ pc[self] = "ARest"
               /\ IF Write = "split"
                     THEN /\ file' = Append(file, Line(self)[2])
                     ELSE /\ TRUE
                          /\ file' = file
               /\ written' = (written \cup {self})
               /\ pc' = [pc EXCEPT ![self] = "Done"]
               /\ UNCHANGED << upos, apos >>

agent(self) == AEnd(self) \/ AWrite(self) \/ ARest(self)

(* Allow infinite stuttering to prevent deadlock on termination. *)
Terminating == /\ \A self \in ProcSet: pc[self] = "Done"
               /\ UNCHANGED vars

Next == (\E self \in Users: user(self))
           \/ (\E self \in Agents: agent(self))
           \/ Terminating

Spec == /\ Init /\ [][Next]_vars
        /\ \A self \in Users : WF_vars(user(self))
        /\ \A self \in Agents : WF_vars(agent(self))

Termination == <>(\A self \in ProcSet: pc[self] = "Done")

\* END TRANSLATION 
=============================================================================
