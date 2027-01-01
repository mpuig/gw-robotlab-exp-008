(* Mode 1..4 = A..D. Status: 1 reply, 2 timeout, 3 absent,
   4 accepted, 5 motion_done. Command: 1 pick, 2 query, 3 close, 4 help. *)
FUNCTION_BLOCK Policy
VAR_INPUT
    Mode, Status, Baseline, Beams : INT;
    Fresh : BOOL;
END_VAR
VAR_OUTPUT
    Command : INT;
END_VAR
VAR
    Stage : INT := 0;
    Retried : BOOL := FALSE;
    Verify : BOOL;
END_VAR
Command := 0;
Verify := FALSE;
CASE Stage OF
    0: Command := 1; Stage := 1;
    1: IF Status = 1 THEN Verify := TRUE;
       ELSIF Status = 2 THEN
           IF Retried THEN Command := 4;
           ELSIF Mode = 1 THEN Command := 1;
           ELSE Command := 2; Stage := 2;
           END_IF;
       END_IF;
    2: IF Status = 3 THEN Command := 1; Stage := 1;
       ELSIF Status = 5 THEN Verify := TRUE;
       ELSIF Status = 4 THEN
           IF Mode = 3 AND Fresh AND ((Beams = 1) OR (Beams = 2)) THEN Command := 3;
           ELSIF Mode = 4 THEN Verify := TRUE;
           ELSE Command := 4;
           END_IF;
       END_IF;
END_CASE;
IF Verify THEN
    IF Mode <> 4 OR (Fresh AND
        (((Baseline = 0) AND ((Beams = 1) OR (Beams = 2)))
        OR (((Baseline = 1) OR (Baseline = 2)) AND (Beams = 3)))) THEN
        Command := 3;
    ELSE Command := 4;
    END_IF;
END_IF;
IF (Command = 1) AND (Status <> 0) THEN Retried := TRUE; END_IF;
IF Command >= 3 THEN Stage := 3; END_IF;
END_FUNCTION_BLOCK
