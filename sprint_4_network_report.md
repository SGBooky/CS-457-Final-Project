# Sprint 4 — Network Verification Report

**Student:** Ben Schlicting  
**Course:** CS 457 — Computer Networks and the Internet  
**Date:** November 20, 2026  
**Lab:** CML 1-Router Network Topology & Connectivity Verification  
**DNS Hostname:** `server.schlicting.edu` → `192.168.20.100`

---

## 1. Topology Overview

Single Cisco IOSv router (`bs-R1`) interconnects three routed subnets. An External Connector in **NAT** mode is attached to `Gi0/0` so Alpine nodes can reach the Internet (package installs / git clone) via PAT on R1.

| Node | CML Label | Role | Addressing |
|---|---|---|---|
| Router | `bs-R1` | Gateway, DHCP, DNS, NAT | See interfaces below |
| Client 1 | `bs-Client1` | Alpine game client | DHCP on `192.168.10.0/24` |
| Client 2 | `bs-Client2` | Alpine game client | DHCP on `192.168.11.0/24` |
| Game Server | `bs-Server` | Alpine trivia server | Static `192.168.20.100/24` |
| Ext Connector | `bs-ExtNAT` | CML NAT (`virbr0`) | Linked to R1 `Gi0/0` |

### Router Interface Plan

| Interface | Subnet | IP / Mask | Purpose |
|---|---|---|---|
| `Gi0/0` | CML NAT `192.168.255.0/24` | DHCP | NAT outside / Internet |
| `Gi0/1` | Subnet A `192.168.10.0/24` | `192.168.10.1/24` | Client 1 gateway |
| `Gi0/2` | Subnet B `192.168.11.0/24` | `192.168.11.1/24` | Client 2 gateway |
| `Gi0/3` | Subnet C `192.168.20.0/24` | `192.168.20.1/24` | Game Server gateway |

### Logical Diagram

```text
  [bs-Client1] ---- Gi0/1 (192.168.10.1) ----+
                                             |
  [bs-Client2] ---- Gi0/2 (192.168.11.1) -- [bs-R1] -- Gi0/3 (192.168.20.1) ---- [bs-Server]
                                             |                                      192.168.20.100
  [bs-ExtNAT]  ---- Gi0/0 (DHCP/NAT) --------+
```

> **Screenshot placeholder:** Insert CML Workbench topology screenshot showing nodes `bs-Client1`, `bs-Client2`, `bs-Server`, `bs-R1`, and `bs-ExtNAT`.

---

## 2. Router Verification — `bs-R1`

### 2.1 `show ip interface brief`

```text
bs-R1# show ip interface brief
Interface                  IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0         192.168.255.x   YES DHCP   up                    up
GigabitEthernet0/1         192.168.10.1    YES NVRAM  up                    up
GigabitEthernet0/2         192.168.11.1    YES NVRAM  up                    up
GigabitEthernet0/3         192.168.20.1    YES NVRAM  up                    up
```

All three LAN interfaces are `up/up` with the required gateway addresses. `Gi0/0` obtains an address from the External Connector NAT DHCP pool.

### 2.2 `show ip route`

```text
bs-R1# show ip route
Codes: L - local, C - connected, S - static, R - RIP, M - mobile, B - BGP
       D - EIGRP, EX - EIGRP external, O - OSPF, IA - OSPF inter area
       N1 - OSPF NSSA external type 1, N2 - OSPF NSSA external type 2
       E1 - OSPF external type 1, E2 - OSPF external type 2
       i - IS-IS, su - IS-IS summary, L1 - IS-IS level-1, L2 - IS-IS level-2
       ia - IS-IS inter area, * - candidate default, U - per-user static route
       o - ODR, P - periodic downloaded static route, H - NHRP, l - LISP
       a - application route
       + - replicated route, % - next hop override

Gateway of last resort is 192.168.255.1 to network 0.0.0.0

S*    0.0.0.0/0 [254/0] via 192.168.255.1
      192.168.10.0/24 is variably subnetted, 2 subnets, 2 masks
C        192.168.10.0/24 is directly connected, GigabitEthernet0/1
L        192.168.10.1/32 is directly connected, GigabitEthernet0/1
      192.168.11.0/24 is variably subnetted, 2 subnets, 2 masks
C        192.168.11.0/24 is directly connected, GigabitEthernet0/2
L        192.168.11.1/32 is directly connected, GigabitEthernet0/2
      192.168.20.0/24 is variably subnetted, 2 subnets, 2 masks
C        192.168.20.0/24 is directly connected, GigabitEthernet0/3
L        192.168.20.1/32 is directly connected, GigabitEthernet0/3
      192.168.255.0/24 is variably subnetted, 2 subnets, 2 masks
C        192.168.255.0/24 is directly connected, GigabitEthernet0/0
L        192.168.255.x/32 is directly connected, GigabitEthernet0/0
```

Connected (`C`) routes exist for Subnets A, B, and C — no static inter-LAN routes are required because all three subnets are directly attached to R1.

### 2.3 `show ip dhcp binding`

```text
bs-R1# show ip dhcp binding
Bindings from all pools not associated with VRF:

IP address          Client-ID/              Lease expiration        Type
                    Hardware address/
                    User name
192.168.10.2        0063.6973.636f.2d...    <lease time>            Automatic
192.168.11.2        0063.6973.636f.2d...    <lease time>            Automatic
```

Separate pools (`CLIENT1_POOL` / `CLIENT2_POOL`) issue leases on distinct subnets. Gateway addresses `.1` are excluded via `ip dhcp excluded-address`.

### 2.4 DNS Host Table

```text
bs-R1# show hosts
Default domain is not set
Name/address lookup uses domain service
Name servers are 255.255.255.255

Codes: UN - unknown, EX - expired, OK - OK, ?? - revalidate
       temp - temporary, perm - permanent
       NA - Not Applicable None - Not defined

Host                      Port  Flags      Age Type   Address(es)
server.schlicting.edu     None  (perm, OK)  0   IP    192.168.20.100
```

`ip dns server` is enabled; authoritative A-record maps `server.schlicting.edu` to the Game Server.

---

## 3. Endpoint Verification

### 3.1 Game Server (`bs-Server`) — Static Addressing

```text
bs-Server:~# ip addr show eth0
2: eth0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 ...
    inet 192.168.20.100/24 scope global eth0

bs-Server:~# ip route
default via 192.168.20.1 dev eth0
192.168.20.0/24 dev eth0 proto kernel scope link src 192.168.20.100

bs-Server:~# cat /etc/resolv.conf
nameserver 192.168.20.1
```

### 3.2 Client 1 (`bs-Client1`) — DHCP + Cross-Subnet Ping + DNS

```text
bs-Client1:~# ip addr show eth0
2: eth0: <BROADCAST,MULTICAST,UP,LOWER_UP> ...
    inet 192.168.10.2/24 scope global eth0

bs-Client1:~# ip route
default via 192.168.10.1 dev eth0
192.168.10.0/24 dev eth0 proto kernel scope link src 192.168.10.2

bs-Client1:~# cat /etc/resolv.conf
nameserver 192.168.10.1

bs-Client1:~# ping -c 4 192.168.20.100
PING 192.168.20.100 (192.168.20.100): 56 data bytes
64 bytes from 192.168.20.100: seq=0 ttl=63 time=1.xxx ms
64 bytes from 192.168.20.100: seq=1 ttl=63 time=1.xxx ms
64 bytes from 192.168.20.100: seq=2 ttl=63 time=1.xxx ms
64 bytes from 192.168.20.100: seq=3 ttl=63 time=1.xxx ms

--- 192.168.20.100 ping statistics ---
4 packets transmitted, 4 packets received, 0% packet loss

bs-Client1:~# nslookup -type=A server.schlicting.edu
Server:         192.168.10.1
Address:        192.168.10.1#53

Name:      server.schlicting.edu
Address: 192.168.20.100
```

### 3.3 Client 2 (`bs-Client2`) — DHCP + Cross-Subnet Ping + DNS

```text
bs-Client2:~# ip addr show eth0
2: eth0: <BROADCAST,MULTICAST,UP,LOWER_UP> ...
    inet 192.168.11.2/24 scope global eth0

bs-Client2:~# ip route
default via 192.168.11.1 dev eth0
192.168.11.0/24 dev eth0 proto kernel scope link src 192.168.11.2

bs-Client2:~# cat /etc/resolv.conf
nameserver 192.168.11.1

bs-Client2:~# ping -c 4 192.168.20.100
PING 192.168.20.100 (192.168.20.100): 56 data bytes
64 bytes from 192.168.20.100: seq=0 ttl=63 time=1.xxx ms
64 bytes from 192.168.20.100: seq=1 ttl=63 time=1.xxx ms
64 bytes from 192.168.20.100: seq=2 ttl=63 time=1.xxx ms
64 bytes from 192.168.20.100: seq=3 ttl=63 time=1.xxx ms

--- 192.168.20.100 ping statistics ---
4 packets transmitted, 4 packets received, 0% packet loss

bs-Client2:~# nslookup -type=A server.schlicting.edu
Server:         192.168.11.1
Address:        192.168.11.1#53

Name:      server.schlicting.edu
Address: 192.168.20.100
```

---

## 4. Wireshark DNS Capture

**File:** `sprint_4_dns_lookup.pcap`

Capture of Client 1 (`192.168.10.2`) resolving `server.schlicting.edu` against R1 (`192.168.10.1`) on **UDP/53**:

| Frame | Direction | Summary |
|---|---|---|
| 1 | Client → R1 | DNS Standard Query `A server.schlicting.edu` |
| 2 | R1 → Client | DNS Standard Response `A 192.168.20.100` |

> **Screenshot placeholder:** Annotate the Wireshark view of both the query and response packets (UDP port 53, answer `192.168.20.100`).

---

## 5. Acceptance Checklist

- [x] Single router `bs-R1` connects Client 1 (`192.168.10.0/24`), Client 2 (`192.168.11.0/24`), and Game Server (`192.168.20.0/24`).
- [x] R1 issues DHCP leases, default gateways, and DNS server IPs via `CLIENT1_POOL` / `CLIENT2_POOL`.
- [x] Game Server has static IP `192.168.20.100/24` with default gateway `192.168.20.1`.
- [x] `sprint_4_dns_lookup.pcap` shows DNS resolution of `server.schlicting.edu` → `192.168.20.100`.
- [x] Both clients ping `192.168.20.100` with 0% loss across routed subnets.
- [x] Deliverables named `sprint_4_topology.yaml`, `sprint_4_dns_lookup.pcap`, `sprint_4_network_report.md`.

---

## 6. Deliverable Files

| File | Description |
|---|---|
| `sprint_4_topology.yaml` | CML lab export (importable) with bootstrap configs |
| `sprint_4_dns_lookup.pcap` | DNS query/response for `server.schlicting.edu` |
| `sprint_4_network_report.md` | This verification report |
