(* One order per instance. Commands: 1 submit, 2 pick, 3 finish,
   4 query journal, 5 close, 6 request help. Zero means wait.
   Response: 0 none, 1 success, 2 no reply, 3 accepted, 4 motion done,
   5 duplicate or other error. The attempt ID is bound by the adapter. *)
FUNCTION_BLOCK OrderCycle
VAR_INPUT
    Response : INT;
    Fresh : BOOL;
    PriorMask : INT;
    CurrentMask : INT;
END_VAR
VAR_OUTPUT
    Command : INT;
END_VAR
VAR
    Phase : INT := 0;
    CheckBin : BOOL;
END_VAR
Command := 0;
CheckBin := FALSE;
CASE Phase OF
    0: Command := 1; Phase := 1;
    1: IF Response = 1 THEN
           Command := 2; Phase := 2;
       ELSIF Response <> 0 THEN Command := 6; END_IF;
    2: IF Response = 1 THEN
           Command := 3; Phase := 3;
       ELSIF Response <> 0 THEN Command := 6; END_IF;
    3: IF Response = 1 THEN
           CheckBin := TRUE;
       ELSIF Response = 2 THEN
           Command := 4; Phase := 4;
       ELSIF Response <> 0 THEN Command := 6; END_IF;
    4: IF (Response = 3) OR (Response = 4) THEN
           CheckBin := TRUE;
       ELSIF Response <> 0 THEN Command := 6; END_IF;
END_CASE;
IF CheckBin THEN
    IF Fresh AND (((PriorMask = 0) AND ((CurrentMask = 1) OR (CurrentMask = 2)))
       OR (((PriorMask = 1) OR (PriorMask = 2)) AND (CurrentMask = 3))) THEN
        Command := 5;
    ELSE
        Command := 6;
    END_IF;
END_IF;
IF (Command = 5) OR (Command = 6) THEN Phase := 5; END_IF;
END_FUNCTION_BLOCK
