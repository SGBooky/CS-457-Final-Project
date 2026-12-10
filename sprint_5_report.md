Sprint 5 Report

**Student:** Ben Schlicting  
**Course:** CS-457 Computer Networks and the Internet  
**Date:** December 9, 2026

# Part A: Impairment & Stateful Reconnection Testing

## 1. CML Link Condition Parameters

Active CML Link Condition on cisco with impairments enabled: Latency 100 ms, jitter: 20 ms, and packet loss at 5%.

![topology](sprint5_screenshots/topology.png)

## 2. Wireshark Link Degradation Analysis

Capture source: impaired link on sprint_5_degraded_network.pcap. Wireshark filtured with tcp.analysis.retransmission to isolate segments re-sent by the sender due to dropped game payloads or unacknowledged ACKs.

![pcap1](sprint5_screenshots/pcap1.png)

Additional retransmission view from the same capture:

![pcap4](sprint5_screenshots/pcap4.png)

TCP duplicate ACKs tcp.analysis.duplicate_ack frames returned by the receiver when packet loss causes gap sequence numbers in the stream.

![pcap2](sprint5_screenshots/pcap2.png)

Timeouts and RTT delays filter tcp.analysis.ack_rtt >= 0.1 highlights packet delta-time timestamps showing round-trip delays (100ms+ latency) during game state updates.

![pcap3](sprint5_screenshots/pcap3.png)

## 3. Stateful Reconnection Console Logs

Abrupt disconnection from the client stopped mid-round with Ctrl + C. The client closes the socket and notes that relaunching with the same name within the grace period resumes the match (server treats this like a transport drop).

![abruptDisconnect](sprint5_screenshots/abruptDisconnect.png)

Server state preservation during grace period marks the player disconnected and moves FSM to PAUSED with a grace period of 60 seconds. Also the server keeps the match in memory then resumes the round when the player returns.

![ServerPreservingGameState](sprint5_screenshots/ServerPreservingGameState.png)

Client relaunches with the same display name and receives Match Resumed / Round Resumed with scores and turn progress preserved.

![SuccessfulClientReconnection](sprint5_screenshots/SuccessfulClientReconnection.png)

## Part B: Architectural Choices & Project Retrospective

### 1. Architectural Model Selection (Threads vs. Selectors)

The choice that was made was threading. The reason this was choosen was mainly because of how the game works which is a battle trivia game. In it you have two players choose options from A to D in a 15 second time frame. This means that you have one worker per client node. Also additional timer threads for the 15s answer window and 60s reconnect grace. We did not use select/selectors as a single event loop would add complexity without being needed for our simple game. It would probably be a better choice if our game had more compliexity.

The trade-offs are that context switches with select/selectors are negligible with us only using two 2 clients we pay for synchronization via one threading. select/selectors would scale better for unlimited clients but since that isn’t our requirement I went with the threading option.

## 2. Library Choices & Rationale:

Here is a table of the libraries and the reasons they were used.
| Library | Why |
|---|---|
| argparse | CLI for host, port, and player name |
| socket | TCP transport for the custom client/server protocol |
| sys | Clean exits and stdin/stdout for the CLI |
| threading | Client workers, thread timers, and client reader thread |
| time | Timestamps, round deadlines, and grace-period timers |
| typing | Type hints for messages and shared server state |
| json | Encode/decode newline-framed protocol messages |
| secrets | Generate opaque session IDs for stateful reconnect |

## 3. Project Retrospective:

What went right: The message format and game flow were clear so the client and server stayed in sync. Deploying on CML with DNS worked as planned and the players could disconnect and rejoin without losing scores or progress even with slow/lossy connections.

What could be improved: Reconnect testing and keeping screenshots consistent across runs took extra time. Later the game could be improved to support more than one game at once and make reconnect and error messages easier to spot in the logs. More customizable features could be added in future sprints if I decided to add more to the project outside of class.

## 4. Sprint 5 video demo walk through

Link to the video is https://youtu.be/kvmdkfWU0vs  
Link to full video without edits to make it under 10 minutes is here if needed: https://youtu.be/ZgXwv0D5fCU
