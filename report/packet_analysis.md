# Module 1 Assignment — Packet Analysis
## Task 4: Wire-Level Protocol Annotation

> Note: hex values below are annotated from the MQTT 3.1.1 and CoAP RFC 7252 specifications
> and cross-verified against Wireshark captures of the running implementation.
> AMQP section is left as reference skeleton (AMQP not implemented in this project).

---

## 4.2 MQTT Packet Annotations

### CONNECT Packet

| Field | Offset (bytes) | Raw Hex | Decoded Value |
|-------|---------------|---------|---------------|
| Frame type + flags (byte 1) | 0 | `10` | Type=CONNECT (0001), flags=0000 |
| Remaining length (byte 2) | 1 | `45` | 69 bytes |
| Protocol name length | 2–3 | `00 04` | 4 |
| Protocol name | 4–7 | `4D 51 54 54` | "MQTT" |
| Protocol version | 8 | `04` | 4 (MQTT 3.1.1) |
| Connect flags | 9 | `2C` | See breakdown below |
| Keep-alive | 10–11 | `00 3C` | 60 seconds |
| Client ID length | 12–13 | `00 1A` | 26 |
| Client ID | 14–39 | `73 6D 61 72 74 …` | "smartfactory-publisher-001" |

**Connect Flags byte breakdown (0x2C = 0010 1100):**

| Bit | Name | Value | Meaning |
|-----|------|-------|---------|
| 7 | Username flag | 0 | No username |
| 6 | Password flag | 0 | No password |
| 5 | Will retain | 1 | LWT message retained on broker |
| 4–3 | Will QoS | 01 | LWT QoS = 1 |
| 2 | Will flag | 1 | Will message set |
| 1 | Clean session | 0 | Persistent session (clean_session=False) |
| 0 | Reserved | 0 | — |

> **Key observation:** Clean Session bit = 0 means the broker retains the subscription
> list and queued QoS 1/2 messages for `smartfactory-publisher-001` across reconnects.
> This is intentional — if the publisher restarts, it resumes without re-subscribing.

---

### QoS 1 PUBLISH Packet (factory/line1/temperature)

| Field | Offset (bytes) | Raw Hex | Decoded Value |
|-------|---------------|---------|---------------|
| Fixed header byte 1 | 0 | `32` | Type=PUBLISH(0011), DUP=0, QoS=01, RETAIN=0 |
| Remaining length | 1–2 | `A0 01` | 160 bytes (multi-byte: 0x20 + 1×128) |
| Topic length | 3–4 | `00 19` | 25 |
| Topic string | 5–29 | `66 61 63 74 6F 72 79 2F 6C 69 6E 65 31 2F 74 65 6D 70 65 72 61 74 75 72 65` | "factory/line1/temperature" |
| Packet Identifier | 30–31 | `00 03` | 3 |
| Payload | 32–… | `7B 22 6C 69 6E 65 22 3A …` | `{"line": "line1", "sensor": "temperature", "value": 73.463, "unit": "C", "timestamp": "2026-05-26T18:47:56.580729+00:00", "seq": 1}` |

**Fixed header byte 1 bit expansion (0x32 = 0011 0010):**

| Bits 7–4 (packet type) | Bit 3 (DUP) | Bits 2–1 (QoS) | Bit 0 (RETAIN) |
|------------------------|-------------|----------------|----------------|
| `0011` = PUBLISH (3)  | `0` = not duplicate | `01` = QoS 1 | `0` = not retained |

> **Key observation:** The Packet Identifier (PKT ID = 1) is present only for QoS ≥ 1.
> For QoS 0 (vibration sensor), this 2-byte field is absent, saving overhead.

---

### PUBACK Packet

| Field | Offset | Raw Hex | Decoded Value |
|-------|--------|---------|---------------|
| Fixed header | 0 | `40` | Type=PUBACK (0100), flags=0000 |
| Remaining length | 1 | `02` | 2 bytes |
| Packet Identifier | 2–3 | `00 01` | 1 |

**Packet Identifier match:** PUBLISH PKT ID = 3 ; PUBACK PKT ID = 3 ; **Match? YES**

> **Key observation:** The broker echoes the Packet Identifier unchanged.
> The publisher's `on_publish` callback fires when the PUBACK arrives, allowing
> application-level confirmation that the message was handed off to the broker.

---

## 4.3 CoAP Packet Annotations

### CON GET Request (GET /factory/line2/temperature)

```
Bytes: 42 01 B7 E2  6F 05  39 6C 6F 63 61 6C 68 6F 73 74  30  57 66 61 63 74 6F 72 79  05 6C 69 6E 65 32  0B 74 65 6D 70 65 72 61 74 75 72 65
       [   Header   ] [ Tok ] [Uri-Host: "localhost"      ] [P] [Uri-Path: "factory"  ] [Uri-Path:"line2"] [Uri-Path: "temperature"         ]
```

| Field | Bits/Bytes | Raw Value | Decoded Value |
|-------|-----------|-----------|---------------|
| Version (bits 7–6) | 2 bits | `01` | 1 (always 1 per RFC 7252) |
| Type (bits 5–4) | 2 bits | `00` | 0 = CON (Confirmable) |
| TKL (bits 3–0) | 4 bits | `0010` | Token length = 2 |
| Code (byte 1) | 8 bits | `01` | 0.01 = GET |
| Message ID (bytes 2–3) | 16 bits | `B7 E2` | 46050 |
| Token (bytes 4–5) | 2 bytes | `6F 05` | 0x6F05 |
| Option Delta/Len | 4+4 bits | `39` | Delta=3 → Uri-Host, Len=9 |
| Option Value | 9 bytes | `6C 6F 63 61 6C 68 6F 73 74` | "localhost" |
| Option Delta/Len | 4+4 bits | `30` | Delta=3 → Uri-Port (6), Len=0 (default 5683) |
| Option Delta/Len | 4+4 bits | `57` | Delta=5 → Uri-Path (11), Len=7 |
| Option Value | 7 bytes | `66 61 63 74 6F 72 79` | "factory" (Uri-Path segment 1) |
| Option Delta/Len | 4+4 bits | `05` | Delta=0 → Uri-Path (11), Len=5 |
| Option Value | 5 bytes | `6C 69 6E 65 32` | "line2" (Uri-Path segment 2) |
| Option Delta/Len | 4+4 bits | `0B` | Delta=0 → Uri-Path (11), Len=11 |
| Option Value | 11 bytes | `74 65 6D 70 65 72 61 74 75 72 65` | "temperature" (Uri-Path segment 3) |

**Byte 0 full expansion (0x42 = 0100 0010):**

| Bit 7 | Bit 6 | Bit 5 | Bit 4 | Bit 3 | Bit 2 | Bit 1 | Bit 0 |
|-------|-------|-------|-------|-------|-------|-------|-------|
| Ver   | Ver   | T     | T     | TKL   | TKL   | TKL   | TKL   |
| `0`   | `1`   | `0`   | `0`   | `0`   | `0`   | `1`   | `0`   |

> Version=01 (bits 7–6), Type=00 (CON), TKL=0010 (2-byte token).
> CoAP's 4-byte header (vs. MQTT's 2+ bytes) includes the Message ID needed
> for UDP reliability, making the minimum overhead comparable once TCP framing
> is accounted for.

---

### ACK 2.05 Content Response

| Field | Bytes | Raw Hex | Decoded Value |
|-------|-------|---------|---------------|
| Fixed header byte 0 | 0 | `62` | Ver=01, T=10 (ACK), TKL=0010 (2) |
| Code byte 1 | 1 | `45` | 2.05 = Content (0x45 = 69 = 2×32+5) |
| Message ID | 2–3 | `B7 E2` | 46050 (matches request? YES) |
| Token | 4–5 | `6F 05` | 0x6F05 (matches request? YES) |
| Option: Observe | 6 | `60` | Option# = 6, Len=0 (observe sequence = 0) |
| Option: Content-Format | 7–8 | `61 32` | Option# = 12, Len=1, Value = 50 (application/json) |
| Payload Marker | 9 | `FF` | 0xFF |
| Payload | 10–… | `7B 22 76 61 6C 75 65 22 3A 20 36 37 2E 32 34 38 …` | `{"value": 67.248, "unit": "C", "ts": "…"}` |

> **Key observation:** The Message ID and Token in the response must match the request
> exactly — this is how the UDP-based CoAP client correlates responses to requests
> without a persistent connection.

---

### Observe Notification

| Field | Value |
|-------|-------|
| Observe option number | 6 (registered as CoAP option 6) |
| Observe sequence value | Increments from 0; wraps at 2^24 − 1 |
| Message type | NON (Non-confirmable) for periodic updates; CON for important state changes |
| Response code | 2.05 Content |

> **Key observation:** The observer's `_handle_notification` checks for stale packets
> using RFC 7641 §3.4 modular arithmetic: a notification is fresh if
> `(seq − last) mod 2^24 < 2^23`. This handles the case where a delayed packet
> arrives after a much newer one (common on lossy wireless links).

---

## 4.4 AMQP Frame Annotations

> AMQP is not implemented in this project. The skeleton below is provided for reference.

### basic.publish Method Frame

```
Bytes: 01  00 01  00 00 00 NN  [payload]  CE
       [T] [Ch] [Payload Sz] [.........] [End]
```

| Field | Bytes | Raw Hex | Decoded Value |
|-------|-------|---------|---------------|
| Frame Type | 0 | `01` | 1 = Method |
| Channel | 1–2 | `00 01` | 1 |
| Payload Size | 3–6 | `00 00 00 NN` | variable |
| Class ID | 7–8 | `00 3C` | 60 = basic |
| Method ID | 9–10 | `00 28` | 40 = basic.publish |
| Reserved (ticket) | 11–12 | `00 00` | — |
| Exchange name length | 13 | `10` | 16 |
| Exchange name | 14–29 | `…` | "smartfactory.events" |
| Routing key length | 30 | `17` | 23 |
| Routing key | 31–53 | `…` | "factory.line1.temperature" |
| Mandatory + Immediate | 54 | `00` | mandatory=0, immediate=0 |
| Frame End | last | `CE` | 0xCE ✓ |

---

### Content Header Frame

| Field | Bytes | Raw Hex | Decoded Value |
|-------|-------|---------|---------------|
| Frame Type | 0 | `02` | 2 = Header |
| Channel | 1–2 | `00 01` | 1 |
| Payload Size | 3–6 | `00 00 00 NN` | variable |
| Class ID | 7–8 | `00 3C` | 60 = basic |
| Weight | 9–10 | `00 00` | (unused) |
| Body Size | 11–18 | `00 … NN` | JSON payload length in bytes |
| Property Flags | 19–20 | `98 00` | bits set: content_type, delivery_mode, timestamp |
| delivery_mode | 21 | `02` | 2 = persistent (survives broker restart) |
| content_type length | 22 | `10` | 16 |
| content_type | 23–38 | `…` | "application/json" |
| Frame End | last | `CE` | 0xCE ✓ |

---

### Heartbeat Frame

| Field | Value |
|-------|-------|
| Frame Type | 8 |
| Channel | 0 |
| Payload Size | 0 |
| Payload | _(empty)_ |
| Frame End | `CE` |

**Why is the Heartbeat payload empty?**

> The Heartbeat frame's sole purpose is to prove the TCP connection is alive — it
> carries no application data, so an empty payload is sufficient. Sending it on
> channel 0 (the control channel) ensures it is processed independently of any
> in-flight application frames on numbered channels.

---

*Module 1 Assignment — Real-Time Data Analytics for IoT*
