# Game State Machine (FSM) Specification — Terminal Trivia

**Student:** Ben Schlicting  
**Course:** CS 457 – Computer Networks  
**Scope:** Server-side authoritative game engine  
**Diagram format:** Mermaid `stateDiagram-v2` (GitHub-renderable)

---

## 1. Overview

The server FSM drives lobby admission, simultaneous answer windows, scoring, win/draw resolution, forfeit handling, reconnect grace periods, and cleanup/reset. Clients are thin terminals; they do not own authoritative state.

Terminal Trivia is simultaneous within each round (both players answer the same question during one window), but the FSM still uses the required lifecycle states, plus an optional pause for reconnect:

`INIT` → `WAITING_FOR_PLAYERS` → `GAME_START` → `PLAYER_TURN` → `EVALUATE_MOVE` → `GAME_OVER` → `CLEANUP`

Reconnect spur: `PLAYER_TURN` / `EVALUATE_MOVE` / `GAME_START` → `PAUSED` → (resume prior state) or → `GAME_OVER` on grace timeout.

---

## 2. Server-Side States

| State | Description |
|---|---|
| `INIT` | Process start / post-cleanup reset. Listening socket ready; no seated players. |
| `WAITING_FOR_PLAYERS` | Zero or one connected player. First accepted client receives `LOBBY_WAIT`. |
| `GAME_START` | Two players seated. Assign `Player_1` / `Player_2`, reset scores, emit `GAME_START`, prepare round 1. |
| `PLAYER_TURN` | Answer window open. Broadcast `QUESTION`. Accept valid `MOVE`s from either player until both answered or 15s timeout. |
| `EVALUATE_MOVE` | Score the round, broadcast `STATE_UPDATE`, decide whether more rounds remain. |
| `PAUSED` | Match frozen after an unexpected transport drop. Seats and scores preserved; 60s grace timer running; `MOVE`s rejected. |
| `GAME_OVER` | Emit final `GAME_OVER` (WIN / DRAW / FORFEIT). |
| `CLEANUP` | Close sockets, clear seats/buffers, return to `INIT` for a subsequent match. |

---

## 3. Mermaid State Diagram (`stateDiagram-v2`)

```mermaid
stateDiagram-v2
    [*] --> INIT

    INIT --> WAITING_FOR_PLAYERS: bind/listen ready

    WAITING_FOR_PLAYERS --> WAITING_FOR_PLAYERS: CONNECT (Player_1)\n send LOBBY_WAIT
    WAITING_FOR_PLAYERS --> GAME_START: CONNECT (Player_2)\n both seats filled
    WAITING_FOR_PLAYERS --> WAITING_FOR_PLAYERS: Player_1 disconnect in lobby\n clear seat
    WAITING_FOR_PLAYERS --> INIT: no players remain / shutdown

    GAME_START --> PLAYER_TURN: assign roles\n send GAME_START + QUESTION (round 1)

    PLAYER_TURN --> PLAYER_TURN: valid MOVE from P1 or P2\n record answer (stay until both/timeout)
    PLAYER_TURN --> PLAYER_TURN: invalid / out-of-window MOVE\n send ERROR (stay)
    PLAYER_TURN --> EVALUATE_MOVE: both answered OR 15s timeout
    PLAYER_TURN --> PAUSED: transport drop / send failure\n preserve session; start 60s grace
    PLAYER_TURN --> GAME_OVER: intentional DISCONNECT (forfeit)\n opponent wins by forfeit

    EVALUATE_MOVE --> PLAYER_TURN: rounds remain\n send STATE_UPDATE + next QUESTION
    EVALUATE_MOVE --> GAME_OVER: round == total_rounds\n send STATE_UPDATE then resolve scores
    EVALUATE_MOVE --> PAUSED: transport drop during scoring\n preserve session; start 60s grace
    EVALUATE_MOVE --> GAME_OVER: intentional DISCONNECT during scoring\n opponent wins by forfeit

    PAUSED --> PLAYER_TURN: RECONNECT both seats live\n send RESUME; restore remaining timer
    PAUSED --> EVALUATE_MOVE: RECONNECT after mid-score pause\n resume scoring
    PAUSED --> GAME_OVER: grace timer expires\n connected opponent wins (reconnect_timeout)
    PAUSED --> CLEANUP: grace expires with no connected opponent

    GAME_OVER --> CLEANUP: broadcast GAME_OVER\n (WIN / DRAW / FORFEIT)

    CLEANUP --> INIT: close sockets\n clear player table / buffers\n ready for next match
```

---

## 4. Transition Tables

### 4.1 Happy Path

| From | Trigger | Actions | To |
|---|---|---|---|
| `INIT` | Server socket ready | Accept connections | `WAITING_FOR_PLAYERS` |
| `WAITING_FOR_PLAYERS` | First valid `CONNECT` | Seat as `Player_1`; send `LOBBY_WAIT` | `WAITING_FOR_PLAYERS` |
| `WAITING_FOR_PLAYERS` | Second valid `CONNECT` | Seat as `Player_2` | `GAME_START` |
| `GAME_START` | Roles assigned | Send `GAME_START` to both; load round 1; send `QUESTION` | `PLAYER_TURN` |
| `PLAYER_TURN` | Both answers in **or** timer expires | Freeze answer window | `EVALUATE_MOVE` |
| `EVALUATE_MOVE` | Rounds remain | Score; `STATE_UPDATE`; next `QUESTION` | `PLAYER_TURN` |
| `EVALUATE_MOVE` | Final round complete | Score; compare totals | `GAME_OVER` |
| `GAME_OVER` | Outcome published | Send `GAME_OVER` | `CLEANUP` |
| `CLEANUP` | Resources reclaimed | Reset in-memory match state | `INIT` |

### 4.2 Role Assignment

| Connect order | Assigned role | Notes |
|---|---|---|
| First accepted `CONNECT` | `Player_1` | Receives `LOBBY_WAIT` until opponent joins |
| Second accepted `CONNECT` | `Player_2` | Triggers `GAME_START` for both |
| Third+ `CONNECT` | *(rejected)* | `ERROR` code `ROOM_FULL`; socket closed |

### 4.3 Move Validation Inside `PLAYER_TURN`

| Condition | Server response | State change |
|---|---|---|
| Valid `MOVE` (`choice` ∈ A–D, matching `round`, first answer) | Record answer; optional lightweight `STATE_UPDATE` (`answered` flags) | Remain in `PLAYER_TURN` |
| Duplicate answer same round | `ERROR` (`ALREADY_ANSWERED`) | Remain in `PLAYER_TURN` |
| `MOVE` outside answer window / wrong state | `ERROR` (`OUT_OF_TURN`) | Remain in current state |
| Bad choice / bad types | `ERROR` (`INVALID_MOVE`) | Remain in `PLAYER_TURN` |
| Malformed JSON / unknown type | `ERROR` (`MALFORMED` / `UNKNOWN_TYPE`) | Remain; do not crash loop |
| Both players answered | Begin scoring | → `EVALUATE_MOVE` |
| 15-second timeout with missing answers | Missing answers treated as incorrect | → `EVALUATE_MOVE` |

Invalid and out-of-turn moves **never** crash the server loop and **never** advance scoring by themselves.

---

## 5. Scoring & Outcome Logic (`EVALUATE_MOVE` → `GAME_OVER`)

1. Compare each recorded choice to the authoritative correct answer.
2. Award `+1` per correct answer; `0` for wrong / missing.
3. Broadcast `STATE_UPDATE` with `last_round_result` and running `scores`.
4. If `round < total_rounds` (10): increment round → `PLAYER_TURN`.
5. Else enter `GAME_OVER`:
   - Higher score → `result: "WIN"`, `winner: <role>`
   - Equal scores → `result: "DRAW"`, `winner: null`

---

## 6. Disconnect, Pause, Reconnect & Forfeit Paths

### 6.1 Graceful Application Disconnect (intentional forfeit)

Client sends `DISCONNECT` (`reason: "forfeit"` / `"quit"`) then closes the socket.

| Current state | Handling |
|---|---|
| `WAITING_FOR_PLAYERS` | Remove seat; stay waiting or return toward `INIT` |
| `GAME_START` / `PLAYER_TURN` / `EVALUATE_MOVE` / `PAUSED` | Opponent wins by forfeit → `GAME_OVER` → `CLEANUP` |
| `GAME_OVER` / `CLEANUP` | Ignore redundant disconnects; finish cleanup |

### 6.2 Transport EOF / Abrupt Drop → `PAUSED`

Clean TCP FIN (`recv() -> b""`) and abrupt drops (`ConnectionResetError`, `BrokenPipeError`, `ConnectionAbortedError`) during an active match **do not** immediately forfeit. Instead:

1. Keep the `ClientSession` (role, `session_id`, display name, scores, answers).
2. Mark the seat `connected=False` and close only the dead socket.
3. Cancel the round timer; remember remaining answer-window time.
4. Enter `PAUSED`; broadcast `GAME_PAUSED` (`grace_sec: 60`) to still-connected peers.
5. Start a 60-second grace timer thread.

Relaunching the client with the **same display name** (`CONNECT`) during the grace window reattaches the preserved seat (no `session_id` required). `RECONNECT` with `session_id` remains supported.

### 6.3 Reconnect During `PAUSED`

Client opens a new TCP connection and sends `RECONNECT` with its `session_id` (issued in `LOBBY_WAIT` / `GAME_START`).

| Outcome | Handling |
|---|---|
| Valid `session_id`, seat offline | Reattach socket; if both seats connected → send `RESUME` and restore prior state |
| Grace expires, one seat still live | That seat wins via `GAME_OVER` (`reason: "reconnect_timeout"`) |
| Grace expires, nobody connected | `CLEANUP` → `INIT` (no winner) |
| Unknown / already-live session | `ERROR` (`UNKNOWN_SESSION` / `ALREADY_CONNECTED`) |

`RESUME` restores role, scores, round, remaining time, and the current `question` so the client can re-render the prompt without waiting for a fresh `QUESTION`.

### 6.4 Forfeit `GAME_OVER` Payload Shape

```json
{
  "msg_type": "GAME_OVER",
  "player_id": "SERVER",
  "payload": {
    "result": "FORFEIT",
    "winner": "Player_1",
    "reason": "opponent_disconnect",
    "final_scores": {"Player_1": 3, "Player_2": 2},
    "rounds_played": 5
  },
  "timestamp": 1727000150
}
```

---

## 7. Pseudo-code Game Loop

```text
state = INIT
while server_running:
    if state == INIT:
        reset_match_tables()
        state = WAITING_FOR_PLAYERS

    elif state == WAITING_FOR_PLAYERS:
        on CONNECT: seat_player()
        if seated_count == 1: send LOBBY_WAIT
        if seated_count == 2: state = GAME_START
        on disconnect: clear_seat()

    elif state == GAME_START:
        assign_roles(Player_1, Player_2)
        scores = {P1:0, P2:0}; round = 1
        broadcast GAME_START
        broadcast QUESTION(round)
        state = PLAYER_TURN

    elif state == PLAYER_TURN:
        accept MOVE / DISCONNECT / socket events until both answered or timeout
        on invalid MOVE: send ERROR; continue
        on intentional DISCONNECT: state = GAME_OVER (forfeit)
        on transport drop: preserve session; state = PAUSED
        else: state = EVALUATE_MOVE

    elif state == EVALUATE_MOVE:
        score_round(); broadcast STATE_UPDATE
        on intentional DISCONNECT: state = GAME_OVER (forfeit)
        on transport drop: preserve session; state = PAUSED
        elif round < 10: round += 1; broadcast QUESTION; state = PLAYER_TURN
        else: state = GAME_OVER

    elif state == PAUSED:
        on RECONNECT (valid session_id): reattach seat
        if both seats connected: send RESUME; restore pre_pause_state + timer
        on grace timeout: forfeit to connected opponent or CLEANUP

    elif state == GAME_OVER:
        broadcast GAME_OVER (WIN/DRAW/FORFEIT)
        state = CLEANUP

    elif state == CLEANUP:
        close_client_sockets(); clear buffers
        state = INIT
```

---

## 8. Post-Game Reset

`CLEANUP` always returns the engine to `INIT` so a subsequent pair of clients can play without restarting the Python process. Listening socket remains open across matches unless the operator shuts the server down.

---

## 9. Acceptance Checklist (FSM)

- [x] Mermaid `stateDiagram-v2` embedded directly in this Markdown file
- [x] Required states modeled: `INIT`, `WAITING_FOR_PLAYERS`, `GAME_START`, `PLAYER_TURN`, `EVALUATE_MOVE`, `GAME_OVER`, `CLEANUP`
- [x] Optional reconnect state modeled: `PAUSED` with 60s grace period + display-name reclaim
- [x] Role assignment (`Player_1` / `Player_2`) documented
- [x] Invalid / out-of-turn moves send `ERROR` and stay in-state
- [x] Intentional `DISCONNECT` produces forfeit → `GAME_OVER` → `CLEANUP`
- [x] Transport drops pause the match, preserve sessions, and allow `RECONNECT`/`RESUME`
- [x] Post-game reset path (`CLEANUP` → `INIT`) defined
