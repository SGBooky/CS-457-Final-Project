<!-- The README.md was written with AI and verified by me for accuracy  -->

# Terminal Trivia — CS-457 Final Project

**Student:** Ben Schlicting  
**Course:** CS-457 Computer Networks and the Internet  
**DNS hostname:** `server.schlicting.edu` → `192.168.20.100`

Terminal Trivia is a 2-player CLI quiz game played over TCP with a custom newline-delimited JSON protocol. An authoritative server hosts one match at a time, sends timed multiple-choice questions, scores answers, and supports abrupt disconnect / reconnect so a player can rejoin without losing scores or round progress. The application was deployed and verified on a Cisco Modeling Labs (CML) 1-router, 3-subnet topology.

---

## Table of Contents

1. [Game Overview](#game-overview)
2. [Requirements](#requirements)
3. [Setup & Execution](#setup--execution)
4. [CLI Flags](#cli-flags)
5. [Protocol Summary](#protocol-summary)
6. [Concurrency Model](#concurrency-model)
7. [Stateful Disconnect & Reconnect](#stateful-disconnect--reconnect)
8. [CML Lab Topology](#cml-lab-topology)
9. [Repository Layout](#repository-layout)
10. [Sprint Deliverables](#sprint-deliverables)
11. [Documentation Index](#documentation-index)

---

## Game Overview

| Item       | Detail                                                              |
| ---------- | ------------------------------------------------------------------- |
| Game       | Terminal Trivia                                                     |
| Players    | Exactly 2 (`Player_1`, `Player_2`)                                  |
| Rounds     | 10                                                                  |
| Turn style | Both players answer the same question within a **15-second** window |
| Scoring    | +1 for a correct answer; higher score wins; equal scores → draw     |
| Transport  | TCP                                                                 |
| Encoding   | JSON, one object per line (`\n`-framed)                             |

---

## Requirements

- **Python 3.10+**
- **Standard library only** (no `pip install` required)
- Ability to reach the game server:
  - Local test: `127.0.0.1`
  - CML lab: client nodes → `server.schlicting.edu` or `192.168.20.100`
- Optional: Wireshark / CML packet capture for network traces

---

## Setup & Execution

### 1. Clone / copy the project

Place the project files on the server and client nodes (for example under `~/game`).

### 2. Start the server

On the game server node (`BS-Server`):

```bash
python3 server.py -p 5000
```

The server listens on `0.0.0.0:5000`.

### 3. Start two clients

On `BS-Client1` and `BS-Client2` (or two local terminals):

```bash
python3 client.py -i server.schlicting.edu -p 5000 -n Alice
python3 client.py -i server.schlicting.edu -p 5000 -n Bob
```

IP works too if DNS is unavailable:

```bash
python3 client.py -i 192.168.20.100 -p 5000 -n Alice
```

### 4. Play

1. First client receives a lobby wait message.
2. Second client triggers match start; both get roles and Round 1.
3. Enter `A`, `B`, `C`, or `D` before the timer expires.
4. After each round, scores update and the next question is sent.
5. Type `quit` to forfeit.

### 5. Local demo mode (optional)

Auto-answer for quick logs:

```bash
python3 client.py -i 127.0.0.1 -p 5000 -n Alice --demo --demo-answers B,B,C,A,D
```

---

## CLI Flags

### `server.py`

| Flag           | Required | Default | Description                                          |
| -------------- | -------- | ------- | ---------------------------------------------------- |
| `-p`, `--port` | Yes      | —       | Listening port (`1024`–`65535`). Binds to `0.0.0.0`. |

Example:

```bash
python3 server.py -p 5000
```

### `client.py`

| Flag             | Required | Default  | Description                                                              |
| ---------------- | -------- | -------- | ------------------------------------------------------------------------ |
| `-i`, `--host`   | Yes      | —        | Server DNS name or IP (resolved with `socket.gethostbyname()`).          |
| `-p`, `--port`   | Yes      | —        | Server port (`1024`–`65535`).                                            |
| `-n`, `--name`   | No       | `Player` | Display name sent in `CONNECT` / used for reconnect matching.            |
| `--demo`         | No       | off      | Auto-answer questions for demos.                                         |
| `--demo-answers` | No       | empty    | Comma-separated `A/B/C/D` list used with `--demo`.                       |
| `--session-id`   | No       | empty    | Optional explicit reconnect token (usually unnecessary if `-n` matches). |

Examples:

```bash
python3 client.py -i server.schlicting.edu -p 5000 -n Alice
python3 client.py -i 192.168.20.100 -p 5000 -n Bob --demo --demo-answers B,C,A
```

---

## Protocol Summary

Messages are **newline-delimited JSON** objects. Shared helpers live in `protocol.py`.

| Type           | Direction          | Purpose                         |
| -------------- | ------------------ | ------------------------------- |
| `CONNECT`      | Client → Server    | Join with display name          |
| `LOBBY_WAIT`   | Server → Client    | Waiting for second player       |
| `GAME_START`   | Server → Clients   | Roles assigned; match begins    |
| `QUESTION`     | Server → Clients   | Round prompt + A–D options      |
| `MOVE`         | Client → Server    | Answer choice for current round |
| `STATE_UPDATE` | Server → Clients   | Scores / round results          |
| `STATE_RESUME` | Server → Client(s) | Resume after reconnect          |
| `ERROR`        | Server → Client    | Validation / room errors        |
| `DISCONNECT`   | Client → Server    | Intentional quit / forfeit      |
| `GAME_OVER`    | Server → Clients   | WIN / DRAW / FORFEIT + finals   |

Example `MOVE`:

```json
{
  "msg_type": "MOVE",
  "player_id": "Player_1",
  "payload": { "choice": "B", "round": 1 },
  "timestamp": 1727000000
}
```

Full schema and FSM: [`docs/protocol_blueprint.md`](docs/protocol_blueprint.md), [`docs/fsm_specification.md`](docs/fsm_specification.md).

---

## Concurrency Model

This project uses **multi-threading** (`threading`), not `select` / `selectors`.

- Main thread owns `accept()`
- One worker thread per client socket (blocking `recv` + dispatch)
- Daemon timer threads for the 15s answer window and 60s reconnect grace
- Shared match state guarded by `threading.RLock`

Rationale and trade-offs: [`docs/concurrency_design.md`](docs/concurrency_design.md) and [`sprint_5_report.md`](sprint_5_report.md) Part B.

---

## Stateful Disconnect & Reconnect

If a client drops mid-match (Ctrl+C, closed terminal, or network loss):

1. Server does **not** wipe the room immediately.
2. FSM moves to **PAUSED** and starts a **60-second** grace period.
3. Opponent is notified; scores / round / turn state stay in memory.
4. Disconnected player relaunches with the **same `-n` name**:

```bash
python3 client.py -i server.schlicting.edu -p 5000 -n Alice
```

5. Server reattaches the new socket and resumes (Match Resumed / `STATE_RESUME` path).

---

## CML Lab Topology

| Node         | Role                            | Addressing                        |
| ------------ | ------------------------------- | --------------------------------- |
| `BS-R1`      | Router, DHCP, authoritative DNS | Gateways `.1` on each subnet      |
| `BS-Client1` | Player client                   | Subnet A `192.168.10.0/24` (DHCP) |
| `BS-Client2` | Player client                   | Subnet B `192.168.11.0/24` (DHCP) |
| `BS-Server`  | Game server                     | Subnet C static `192.168.20.100`  |
| `BS-ExtConn` | External / NAT                  | Lab outside connectivity          |

DNS: `server.schlicting.edu` → `192.168.20.100` on `BS-R1`.

### Sprint 5 link impairment (example)

On **BS-R1 Gi0/3 ↔ BS-Server eth0**:

- Latency: **100 ms**
- Jitter: **20 ms**
- Packet loss: **5%**

Capture used for degradation analysis: [`sprint_5_degraded_network.pcap`](sprint_5_degraded_network.pcap).

---

## Repository Layout

```text
.
├── README.md                         # Project entrypoint (this file)
├── server.py                         # Authoritative TCP game server
├── client.py                         # CLI trivia client
├── protocol.py                       # Framing + shared message helpers
├── sow_template.md                   # Statement of Work
├── .gitignore
│
├── docs/
│   ├── protocol_blueprint.md         # Message schema / protocol design
│   ├── fsm_specification.md          # Game FSM
│   ├── concurrency_design.md         # Threading architecture
│   └── ai_prompts.md                 # AI usage notes
│
├── sprint_4_network_report.md        # Sprint 4 connectivity report
├── sprint_4_topology.yaml            # CML topology export
├── sprint_4_dns_lookup.pcap          # DNS capture
├── sprint4_screenshots/              # Sprint 4 evidence images
│
├── sprint_5_report.md                # Sprint 5 impairment + architecture report
├── sprint_5_degraded_network.pcap    # Impaired-link Wireshark capture
├── sprint5_screenshots/              # Sprint 5 evidence images
└── sprint_5_video_walkthrough.mp4    # Voiceover walkthrough (add if stored in-repo)
```

---

## Sprint Deliverables

| Sprint | Focus                                | Key files                                                                                                  |
| ------ | ------------------------------------ | ---------------------------------------------------------------------------------------------------------- |
| 0–1    | SOW, protocol, FSM                   | `sow_template.md`, `docs/protocol_blueprint.md`, `docs/fsm_specification.md`                               |
| 2      | Concurrency design                   | `docs/concurrency_design.md`                                                                               |
| 3      | Implementation                       | `server.py`, `client.py`, `protocol.py`                                                                    |
| 4      | CML topology & connectivity          | `sprint_4_network_report.md`, `sprint_4_topology.yaml`, `sprint_4_dns_lookup.pcap`, `sprint4_screenshots/` |
| 5      | Impairment, reconnect, retrospective | `sprint_5_report.md`, `sprint_5_degraded_network.pcap`, `sprint5_screenshots/`, video walkthrough          |

### Video walkthrough

- **File / URL:** `sprint_5_video_walkthrough.mp4` _(or paste a playable link here)_
- **Length:** ≤ 10 minutes (network explanation + gameplay / reconnect demo)
- **Narration:** student voiceover (no AI TTS)

---

## Documentation Index

| Doc                                                      | Description                                                                     |
| -------------------------------------------------------- | ------------------------------------------------------------------------------- |
| [sow_template.md](sow_template.md)                       | Statement of Work and game scope                                                |
| [docs/protocol_blueprint.md](docs/protocol_blueprint.md) | Custom protocol blueprint                                                       |
| [docs/fsm_specification.md](docs/fsm_specification.md)   | Finite state machine                                                            |
| [docs/concurrency_design.md](docs/concurrency_design.md) | Threading vs selectors rationale                                                |
| [sprint_4_network_report.md](sprint_4_network_report.md) | CML topology and connectivity verification                                      |
| [sprint_5_report.md](sprint_5_report.md)                 | Link impairment, Wireshark analysis, reconnect logs, architecture retrospective |

---
