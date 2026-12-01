# Sprint 4: CML 1-Router Network Topology & Connectivity Verification

**Student:** Ben Schlicting (`BS` initials)  
**Course:** CS-457 Computer Networks and the Internet  
**CML Lab:** `Sprint_4_1Router_Topology`  
**DNS hostname:** `server.schlicting.edu` → `192.168.20.100`  
**Date:** December 1, 2026

---

## 1. Topology Screenshot (Custom Node Names)

Nodes use the required `<initials>-*` naming:

- `BS-R1`
- `BS-Client1`
- `BS-Client2`
- `BS-Server`
- `BS-ExtConn` (NAT External Connector)

| Subnet | Network | Gateway (R1) | Endpoint |
|--------|---------|--------------|----------|
| A | `192.168.10.0/24` | Gi0/1 `192.168.10.1` | `BS-Client1` (DHCP) |
| B | `192.168.11.0/24` | Gi0/2 `192.168.11.1` | `BS-Client2` (DHCP) |
| C | `192.168.20.0/24` | Gi0/3 `192.168.20.1` | `BS-Server` static `192.168.20.100` |
| External | `192.168.255.0/24` | Gi0/0 DHCP + NAT outside | `BS-ExtConn` |

![CML topology with BS-R1, BS-Client1, BS-Client2, BS-Server, BS-ExtConn](sprint4_screenshots/topology_bs_r1.png)

---

## 2. Router Interfaces — `show ip interface brief`

All required interfaces are `up/up`:

- Gi0/0: `192.168.255.230` (DHCP, NAT outside)
- Gi0/1: `192.168.10.1` (Subnet A)
- Gi0/2: `192.168.11.1` (Subnet B)
- Gi0/3: `192.168.20.1` (Subnet C)

![BS-R1 show ip interface brief](sprint4_screenshots/02_show_ip_int_br.png)

---

## 3. Routing Table — `show ip route`

Connected (`C`) routes exist for all three internal subnets; default route via External Connector:

```
S*  0.0.0.0/0 via 192.168.255.1
C   192.168.10.0/24  GigabitEthernet0/1
C   192.168.11.0/24  GigabitEthernet0/2
C   192.168.20.0/24  GigabitEthernet0/3
```

`show hosts` confirms authoritative A-record:

`server.schlicting.edu` → `192.168.20.100` `(perm, OK)`

![BS-R1 show ip route and show hosts](sprint4_screenshots/03_show_ip_route_hosts.png)

---

## 4. DHCP — `show ip dhcp binding` / pools

Separate pools `CLIENT1_POOL` and `CLIENT2_POOL` with active automatic leases:

| Client | Leased IP | Type |
|--------|-----------|------|
| BS-Client1 | `192.168.10.2` | Automatic |
| BS-Client2 | `192.168.11.2` | Automatic |

![BS-R1 DHCP bindings and pools](sprint4_screenshots/04_dhcp_binding.png)

---

## 5. BS-Client1 — Addressing, Ping, DNS

Verified on `BS-Client1`:

- IP: `192.168.10.2/24`
- Default GW: `192.168.10.1`
- DNS: `nameserver 192.168.10.1`
- `ping -c 4 192.168.20.100` → **0% packet loss**
- `nslookup -type=A server.schlicting.edu` → `192.168.20.100`

![BS-Client1 verification](sprint4_screenshots/05_client1.png)

---

## 6. BS-Client2 — Addressing, Ping, DNS

Verified on `BS-Client2`:

- IP: `192.168.11.2/24`
- Default GW: `192.168.11.1`
- DNS: `nameserver 192.168.11.1`
- `ping -c 4 192.168.20.100` → **0% packet loss**
- `nslookup -type=A server.schlicting.edu` → `192.168.20.100`

![BS-Client2 verification](sprint4_screenshots/06_client2.png)

---

## 7. BS-Server — Static IP & Default Gateway

Verified on `BS-Server`:

- Static IP: `192.168.20.100/24`
- Default route: `default via 192.168.20.1`
- Resolver: `nameserver 192.168.20.1`

![BS-Server static addressing](sprint4_screenshots/07_server.png)

---

## 8. Annotated Wireshark DNS Exchange

**PCAP file:** `sprint_4_dns_lookup.pcap`  
**Capture link:** BS-R1 Gi0/1 ↔ BS-Client1 eth0  
**Wireshark filter:** `dns`

| Frame | Direction | Annotation |
|------:|-----------|------------|
| 1 | `192.168.10.2` → `192.168.10.1` | DNS **Standard query** `A server.schlicting.edu` (UDP/53) |
| 2 | `192.168.10.1` → `192.168.10.2` | DNS **Standard query response** `A 192.168.20.100` |

![Wireshark DNS query and response for server.schlicting.edu](sprint4_screenshots/08_wireshark_dns.png)

---

## 9. Deliverables Checklist

| Required file | Present |
|---------------|---------|
| `sprint_4_topology.yaml` | Yes — CML export with R1 + Subnets A/B/C + ExtConn |
| `sprint_4_dns_lookup.pcap` | Yes — DNS query/response returning `192.168.20.100` |
| `sprint_4_network_report.md` | Yes — this report with topology + CLI + client + Wireshark screenshots |

**Acceptance**

- [x] Single router connects Client1 (`192.168.10.0/24`), Client2 (`192.168.11.0/24`), Server (`192.168.20.0/24`)
- [x] Separate DHCP pools; active leases for both clients
- [x] Server static `192.168.20.100/24` with GW `192.168.20.1`
- [x] DNS `server.schlicting.edu` → `192.168.20.100` from both clients; PCAP shows UDP/53
- [x] Zero-loss ICMP from both clients to game server
- [x] Custom names: `BS-Client1`, `BS-Client2`, `BS-Server`, `BS-R1`
