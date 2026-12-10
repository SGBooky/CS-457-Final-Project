#!/usr/bin/env python3
"""Terminal Trivia CLI client — Sprint 3+ reconnect-capable implementation.

Thin terminal: renders server pushes and submits CONNECT / MOVE / DISCONNECT /
RECONNECT. Restores the active question from RESUME after a grace-period reconnect.
Does not compute authoritative scores or winners locally.
"""

from __future__ import annotations

import argparse
import socket
import sys
import threading
import time
from typing import Any

from protocol import make_message, recv_messages, send_message

VALID_CHOICES = frozenset({"A", "B", "C", "D"})
RECONNECT_ATTEMPTS: int = 6
RECONNECT_DELAY_SEC: float = 2.0


class TriviaClient:
    """Interactive (or demo) Terminal Trivia client."""

    def __init__(
        self,
        host: str,
        port: int,
        display_name: str,
        demo: bool = False,
        demo_answers: list[str] | None = None,
        session_id: str | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.display_name = display_name
        self.demo = demo
        self.demo_answers = demo_answers or []
        self.demo_index = 0

        self.sock: socket.socket | None = None
        self.recv_buffer = bytearray()
        self.role: str | None = None
        self.session_id: str | None = session_id
        self.current_round: int | None = None
        self.awaiting_answer = False
        self.game_over = False
        self.match_paused = False
        self.lock = threading.Lock()
        self.running = True
        self.intentional_close = False

    def log(self, message: str) -> None:
        print(message, flush=True)

    def banner(self, title: str) -> None:
        line = "=" * 52
        self.log(f"\n{line}\n  {title}\n{line}")

    def open_tcp(self) -> None:
        """Resolve hostname via DNS and open a TCP stream socket.

        Raises ``socket.gaierror`` / ``OSError`` on failure (used by reconnect).
        """
        server_ip = socket.gethostbyname(self.host)
        self.log(f"[CLIENT] Resolved '{self.host}' -> {server_ip}")
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.connect((server_ip, self.port))
        self.log(f"[CLIENT] Connected to {self.host}:{self.port}")

    def connect_tcp(self) -> None:
        """Initial connect; exits the process on DNS / TCP failure."""
        try:
            self.open_tcp()
        except socket.gaierror:
            print(f"[ERROR] Unable to resolve DNS hostname '{self.host}'.")
            print(
                "Please check your Cisco router DNS configuration "
                "('ip dns server' / 'ip host') or verify domain spelling."
            )
            sys.exit(1)
        except OSError as exc:
            print(f"[ERROR] Unable to connect to {self.host}:{self.port} ({exc})")
            sys.exit(1)

    def send(self, message: dict[str, Any]) -> None:
        assert self.sock is not None
        send_message(self.sock, message)

    def send_connect(self) -> None:
        msg = make_message(
            "CONNECT",
            self.display_name,
            {"display_name": self.display_name},
        )
        self.send(msg)

    def send_reconnect(self) -> None:
        assert self.session_id is not None
        msg = make_message(
            "RECONNECT",
            self.role or self.display_name,
            {
                "session_id": self.session_id,
                "display_name": self.display_name,
            },
        )
        self.send(msg)

    def send_move(self, choice: str) -> None:
        if self.current_round is None:
            return
        msg = make_message(
            "MOVE",
            self.role or self.display_name,
            {"choice": choice, "round": self.current_round},
        )
        self.send(msg)
        self.awaiting_answer = False
        self.log(f"[CLIENT] Submitted answer: {choice}")

    def send_disconnect(self, reason: str = "quit") -> None:
        if self.sock is None:
            return
        self.intentional_close = True
        try:
            self.send(
                make_message(
                    "DISCONNECT",
                    self.role or self.display_name,
                    {"reason": reason},
                )
            )
        except OSError:
            pass

    def render_question(self, payload: dict[str, Any], *, resumed: bool = False) -> None:
        title = f"Round {payload.get('round')} — Your Turn"
        if resumed:
            title = f"Round {payload.get('round')} — Resumed"
        self.banner(title)
        self.log(payload.get("prompt", ""))
        options = payload.get("options", {})
        for key in ("A", "B", "C", "D"):
            if key in options:
                self.log(f"  {key}) {options[key]}")
        limit = payload.get("time_limit_sec", 15)
        self.log(f"\nAnswer with A/B/C/D within {limit}s (or 'quit' to forfeit).")

    def render_state(self, payload: dict[str, Any]) -> None:
        status = payload.get("status")
        scores = payload.get("scores", {})
        answered = payload.get("answered", {})
        self.log("\n--- Scoreboard ---")
        self.log(f"  Player_1: {scores.get('Player_1', 0)}")
        self.log(f"  Player_2: {scores.get('Player_2', 0)}")

        if status == "waiting_for_answers":
            p1 = "answered" if answered.get("Player_1") else "waiting..."
            p2 = "answered" if answered.get("Player_2") else "waiting..."
            self.log(f"  Status: Waiting for answers (P1: {p1}, P2: {p2})")
            if self.role and answered.get(self.role):
                self.log("  You answered — waiting for the other player...")
        elif status == "round_complete":
            result = payload.get("last_round_result") or {}
            correct = result.get("correct_choice")
            self.log(f"  Round complete. Correct answer: {correct}")
            for role in ("Player_1", "Player_2"):
                entry = result.get(role) or {}
                mark = "correct" if entry.get("correct") else "incorrect"
                self.log(
                    f"  {role}: chose {entry.get('choice')} ({mark}, "
                    f"+{entry.get('points_awarded', 0)})"
                )

    def render_game_over(self, payload: dict[str, Any]) -> None:
        self.banner("GAME OVER")
        self.log(f"Result : {payload.get('result')}")
        self.log(f"Winner : {payload.get('winner')}")
        self.log(f"Reason : {payload.get('reason')}")
        finals = payload.get("final_scores", {})
        self.log(f"Final  : Player_1={finals.get('Player_1')}  Player_2={finals.get('Player_2')}")
        self.log(f"Rounds : {payload.get('rounds_played')}")

    def render_paused(self, payload: dict[str, Any]) -> None:
        self.banner("Match Paused")
        self.log(payload.get("message", "Waiting for reconnect..."))
        self.log(f"Grace period: {payload.get('grace_sec')}s")
        scores = payload.get("scores", {})
        if scores:
            self.log(f"Scores: P1={scores.get('Player_1', 0)}  P2={scores.get('Player_2', 0)}")

    def apply_resume(self, payload: dict[str, Any]) -> None:
        """Restore role, scores context, and the active question after reconnect."""
        self.match_paused = False
        self.role = payload.get("role", self.role)
        if payload.get("session_id"):
            self.session_id = payload.get("session_id")
        self.current_round = payload.get("round", self.current_round)

        self.banner("Match Resumed")
        self.log(f"You are {self.role}")
        if payload.get("opponent"):
            self.log(f"Opponent: {payload.get('opponent')}")
        scores = payload.get("scores", {})
        self.log(
            f"Scores: Player_1={scores.get('Player_1', 0)}  "
            f"Player_2={scores.get('Player_2', 0)}"
        )
        remaining = payload.get("time_remaining_sec")
        if remaining is not None:
            self.log(f"Time remaining this round: {remaining}s")

        question = payload.get("question")
        already = bool(payload.get("already_answered"))
        if isinstance(question, dict) and question.get("prompt"):
            self.current_round = question.get("round", self.current_round)
            self.awaiting_answer = not already
            self.render_question(question, resumed=True)
            if already:
                self.log("[CLIENT] You already answered this round — waiting for scoring.")
            elif self.demo and self.awaiting_answer:
                self._demo_answer()
        else:
            self.awaiting_answer = False
            self.log("[CLIENT] No active question to restore.")

    def handle_message(self, msg: dict[str, Any]) -> None:
        msg_type = msg.get("msg_type")
        payload = msg.get("payload", {})

        if msg_type == "LOBBY_WAIT":
            self.role = payload.get("role", self.role)
            if payload.get("session_id"):
                self.session_id = payload.get("session_id")
            self.banner("Lobby")
            self.log(payload.get("message", "Waiting for Player 2..."))
            self.log(f"Assigned role: {self.role}")
            if self.session_id:
                self.log(f"Session id: {self.session_id}")

        elif msg_type == "GAME_START":
            self.role = payload.get("role", self.role)
            if payload.get("session_id"):
                self.session_id = payload.get("session_id")
            self.match_paused = False
            self.banner("Match Starting")
            self.log(f"You are {self.role}")
            self.log(f"Opponent: {payload.get('opponent')}")
            if self.session_id:
                self.log(f"Session id: {self.session_id}")
            self.log(
                f"Rounds: {payload.get('total_rounds')} | "
                f"Time limit: {payload.get('time_limit_sec')}s"
            )

        elif msg_type == "QUESTION":
            self.match_paused = False
            self.current_round = payload.get("round")
            self.awaiting_answer = True
            self.render_question(payload)
            if self.demo:
                self._demo_answer()

        elif msg_type == "STATE_UPDATE":
            self.render_state(payload)

        elif msg_type == "GAME_PAUSED":
            self.match_paused = True
            self.awaiting_answer = False
            self.render_paused(payload)

        elif msg_type == "RESUME":
            self.apply_resume(payload)

        elif msg_type == "ERROR":
            self.log(
                f"[ERROR] {payload.get('code')}: {payload.get('detail')} "
                f"(recoverable={payload.get('recoverable')})"
            )
            if payload.get("recoverable") is False:
                self.running = False

        elif msg_type == "GAME_OVER":
            self.game_over = True
            self.match_paused = False
            self.awaiting_answer = False
            self.session_id = None
            self.render_game_over(payload)
            self.running = False

        else:
            self.log(f"[CLIENT] Ignoring message type: {msg_type}")

    def _demo_answer(self) -> None:
        """Auto-submit the next scripted choice for execution-log demos."""
        if not self.awaiting_answer:
            return
        if self.demo_index < len(self.demo_answers):
            choice = self.demo_answers[self.demo_index]
            self.demo_index += 1
        else:
            choice = "A"
        # Small delay so both clients' output interleaves cleanly in logs.
        time.sleep(0.15)
        self.send_move(choice)

    def _try_reconnect(self) -> bool:
        """Open a new TCP session and RECONNECT with the preserved session_id."""
        if not self.session_id or self.game_over or self.intentional_close:
            return False

        self.log(
            f"[CLIENT] Connection lost — attempting reconnect "
            f"(session={self.session_id}, up to {RECONNECT_ATTEMPTS} tries)..."
        )
        for attempt in range(1, RECONNECT_ATTEMPTS + 1):
            if not self.running or self.intentional_close or self.game_over:
                return False
            try:
                if self.sock is not None:
                    try:
                        self.sock.close()
                    except OSError:
                        pass
                self.recv_buffer = bytearray()
                self.open_tcp()
                self.send_reconnect()
                self.log(f"[CLIENT] Reconnect attempt {attempt} succeeded.")
                return True
            except (OSError, socket.gaierror) as exc:
                self.log(f"[CLIENT] Reconnect attempt {attempt} failed: {exc}")
            time.sleep(RECONNECT_DELAY_SEC)
        return False

    def reader_loop(self) -> None:
        while self.running:
            assert self.sock is not None
            lost = False
            while self.running and not lost:
                try:
                    messages = recv_messages(self.sock, self.recv_buffer)
                except ConnectionError:
                    self.log("[CLIENT] Server closed the connection.")
                    lost = True
                    break
                except ValueError:
                    self.log("[CLIENT] Received malformed framed data.")
                    continue
                except (
                    ConnectionResetError,
                    BrokenPipeError,
                    ConnectionAbortedError,
                    OSError,
                ) as exc:
                    self.log(f"[CLIENT] Connection lost: {exc}")
                    lost = True
                    break

                for message in messages:
                    with self.lock:
                        self.handle_message(message)

            if not lost:
                break
            if self.intentional_close or self.game_over or not self.running:
                break
            if self.session_id and self._try_reconnect():
                continue
            self.running = False
            break

    def input_loop(self) -> None:
        """Blocking stdin reader for A/B/C/D or quit (interactive mode only)."""
        while self.running:
            try:
                line = sys.stdin.readline()
            except EOFError:
                break
            if line == "":
                # EOF on stdin — keep running until server closes (demo pipes, etc.).
                while self.running:
                    time.sleep(0.1)
                break

            text = line.strip().upper()
            if not text:
                continue
            if text in {"Q", "QUIT", "EXIT"}:
                self.send_disconnect("forfeit")
                self.running = False
                break
            if text in VALID_CHOICES:
                with self.lock:
                    if self.match_paused:
                        self.log("[CLIENT] Match is paused — wait for reconnect/resume.")
                    elif self.awaiting_answer and self.current_round is not None:
                        self.send_move(text)
                    else:
                        self.log("[CLIENT] No active question — wait for your turn.")
            else:
                self.log("[CLIENT] Enter A, B, C, D, or quit.")

    def run(self) -> None:
        self.connect_tcp()
        assert self.sock is not None
        if self.session_id:
            self.log(f"[CLIENT] Rejoining with session_id={self.session_id}")
            self.send_reconnect()
        else:
            self.send_connect()

        reader = threading.Thread(target=self.reader_loop, daemon=True, name="Reader")
        reader.start()

        try:
            if self.demo:
                while self.running:
                    time.sleep(0.1)
            else:
                self.input_loop()
        except KeyboardInterrupt:
            # No DISCONNECT message — server treats this like a transport drop and PAUSEs.
            self.log(
                "\n[CLIENT] Interrupted — closing socket. "
                "Relaunch with the same -n name within the grace period to resume."
            )
        finally:
            self.running = False
            reader.join(timeout=2.0)
            if self.sock is not None:
                try:
                    self.sock.close()
                except OSError:
                    pass
            self.log("[CLIENT] Disconnected.")


def validate_port(value: str) -> int:
    """Argparse type: require an integer port in 1024–65535."""
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Port must be an integer.") from exc
    if port < 1024 or port > 65535:
        raise argparse.ArgumentTypeError("Port must be in range 1024-65535.")
    return port


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="client.py",
        description="Terminal Trivia CLI client (TCP, newline-delimited JSON).",
    )
    parser.add_argument(
        "-i",
        "--host",
        required=True,
        help="Server DNS hostname or IP (required; resolved via socket.gethostbyname()).",
    )
    parser.add_argument(
        "-p",
        "--port",
        type=validate_port,
        required=True,
        help="Server port (required; range 1024-65535).",
    )
    parser.add_argument(
        "-n",
        "--name",
        default="Player",
        help="Display name sent in CONNECT (default: Player).",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Auto-answer questions for local execution-log demos.",
    )
    parser.add_argument(
        "--demo-answers",
        default="",
        help="Comma-separated A/B/C/D answers used with --demo (e.g. B,B,C).",
    )
    parser.add_argument(
        "--session-id",
        default="",
        help=(
            "Optional explicit reconnect token. Usually unnecessary: after a drop, "
            "relaunch with the same -n display name during the pause grace period."
        ),
    )
    return parser.parse_args(argv)


def main() -> None:
    args = parse_args()
    answers = [a.strip().upper() for a in args.demo_answers.split(",") if a.strip()]
    for ans in answers:
        if ans not in VALID_CHOICES:
            print(f"[ERROR] Invalid demo answer '{ans}'. Use A/B/C/D.")
            sys.exit(1)

    session_id = args.session_id.strip() or None
    client = TriviaClient(
        host=args.host,
        port=args.port,
        display_name=args.name,
        demo=args.demo,
        demo_answers=answers,
        session_id=session_id,
    )
    client.run()


if __name__ == "__main__":
    main()
