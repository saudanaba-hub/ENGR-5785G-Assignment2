"""
Module 1 Assignment — Task 2.2
CoAP Observer Client

Complete all TODO sections.

Run with:  python -m src.coap.observer
"""

import asyncio
import json
import logging
from datetime import datetime, timezone

import aiocoap
from aiocoap import Message, Code

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s")
log = logging.getLogger(__name__)

SERVER_BASE = "coap://localhost"
OBSERVE_DURATION = 60   # seconds before clean deregister

# CoAP Observe sequence numbers are 24-bit; wrap-around check threshold
_SEQ_MAX = (1 << 24)
_SEQ_WINDOW = _SEQ_MAX // 2  # freshness window per RFC 7641 §3.4


class FactoryObserver:
    """Observes CoAP sensor resources and reassembles Block2 transfers."""

    def __init__(self):
        self._ctx = None
        self._last_seq: dict[str, int] = {}     # uri -> last observe sequence number
        self._stale_count: dict[str, int] = {}  # uri -> stale notification count

    # ── Setup ──────────────────────────────────────────────────────────────────

    async def start(self) -> None:
        """Create the aiocoap client context."""
        self._ctx = await aiocoap.Context.create_client_context()

    async def stop(self) -> None:
        """Clean up the context."""
        if self._ctx:
            await self._ctx.shutdown()

    # ── Observation ────────────────────────────────────────────────────────────

    async def observe_resource(self, uri: str) -> None:
        """
        TODO 1: Subscribe to a single observable CoAP resource.
        Requirements:
          - Build a GET request with observe=0 (register)
          - Use self._ctx.request(request_obj) to get a RequestObservation
          - Iterate over the observation using `async for response in pr.observation:`
          - For each notification, call _handle_notification(uri, response)
          - After OBSERVE_DURATION seconds, cancel the observation (pr.observation.cancel())
          - Log "Deregistered from {uri}" after cancellation
        Hint: wrap the observation loop in asyncio.wait_for or use asyncio.create_task
              to run both line1 and line2 observations concurrently.
        """
        request = Message(code=Code.GET, uri=uri, observe=0)
        pr = self._ctx.request(request)

        async def _consume():
            async for response in pr.observation:
                self._handle_notification(uri, response)

        consume_task = asyncio.ensure_future(_consume())
        try:
            await asyncio.wait_for(asyncio.shield(consume_task), timeout=OBSERVE_DURATION)
        except asyncio.TimeoutError:
            pass
        finally:
            pr.observation.cancel()
            consume_task.cancel()
            try:
                await consume_task
            except asyncio.CancelledError:
                pass
        log.info("Deregistered from %s", uri)

    def _handle_notification(self, uri: str, response: Message) -> None:
        """
        TODO 2: Process a single Observe notification.
        Requirements:
          - Extract the Observe option sequence number from response.opt.observe
          - Check for stale notification:
              * If the sequence number <= last seen (accounting for wrap-around at 2^24):
                  - Increment self._stale_count[uri]
                  - Log "STALE notification on {uri}: seq={seq} <= last={last}"
                  - RETURN (do not process the stale value)
          - Update self._last_seq[uri]
          - Parse response.payload as JSON
          - Log:
              [OBSERVE] {uri}  seq={seq}  val={value} {unit}  @ {timestamp}
        """
        seq = getattr(response.opt, "observe", None)
        if seq is None:
            # Not an observe notification — treat as a plain response
            seq = 0

        last = self._last_seq.get(uri)
        if last is not None:
            # RFC 7641 §3.4 freshness check (handles 24-bit wrap-around)
            diff = (seq - last) % _SEQ_MAX
            if diff == 0 or diff >= _SEQ_WINDOW:
                self._stale_count[uri] = self._stale_count.get(uri, 0) + 1
                log.warning("STALE notification on %s: seq=%d <= last=%d", uri, seq, last)
                return

        self._last_seq[uri] = seq

        try:
            data = json.loads(response.payload)
            value = data.get("value", "?")
            unit  = data.get("unit", "")
            ts    = data.get("ts", "?")
        except (json.JSONDecodeError, AttributeError):
            data  = {}
            value = response.payload.decode("utf-8", errors="replace")
            unit  = ""
            ts    = "?"

        log.info("[OBSERVE] %s  seq=%d  val=%s %s  @ %s", uri, seq, value, unit, ts)

    # ── Block2 Transfer ────────────────────────────────────────────────────────

    async def fetch_manifest(self) -> None:
        """
        TODO 3: Perform a GET on /factory/manifest and reassemble Block2.
        Requirements:
          - aiocoap handles Block2 reassembly automatically — just await the response
          - Log: "Manifest received: {len(payload)} bytes"
          - Parse as JSON and count the number of top-level items
          - Log: "Firmware entries in manifest: {count}"
          - Log: "Block2 transfer complete"

        Bonus: manually track how many Block2 blocks were received by
               checking response.opt.block2 if available.
        """
        uri = f"{SERVER_BASE}/factory/manifest"
        request = Message(code=Code.GET, uri=uri)
        response = await self._ctx.request(request).response

        payload = response.payload
        log.info("Manifest received: %d bytes", len(payload))

        try:
            data = json.loads(payload)
            if isinstance(data, list):
                count = len(data)
            elif isinstance(data, dict):
                # Our manifest stores entries under "entries" key
                count = len(data.get("entries", data))
            else:
                count = 0
            log.info("Firmware entries in manifest: %d", count)
        except json.JSONDecodeError as exc:
            log.error("Failed to parse manifest JSON: %s", exc)

        # Bonus: report Block2 info if available
        block2 = getattr(response.opt, "block2", None)
        if block2 is not None:
            log.info("Block2 option present — size_exp=%d", block2.size_exponent)

        log.info("Block2 transfer complete")

    # ── Run ────────────────────────────────────────────────────────────────────

    async def run(self) -> None:
        """
        TODO 4: Run all observations concurrently, then fetch the manifest.
        Requirements:
          - Start observe_resource for both:
              coap://localhost/factory/line1/temperature
              coap://localhost/factory/line2/temperature
          - Run them concurrently using asyncio.gather
          - After both complete (OBSERVE_DURATION seconds), call fetch_manifest
          - Print a final summary: stale notification counts per URI
        """
        await self.start()
        try:
            uri1 = f"{SERVER_BASE}/factory/line1/temperature"
            uri2 = f"{SERVER_BASE}/factory/line2/temperature"

            log.info("Observing %s and %s for %d seconds…", uri1, uri2, OBSERVE_DURATION)
            await asyncio.gather(
                self.observe_resource(uri1),
                self.observe_resource(uri2),
            )

            await self.fetch_manifest()

            print("\n── Stale Notification Summary ───────────────")
            for uri in (uri1, uri2):
                stale = self._stale_count.get(uri, 0)
                print(f"  {uri}  →  {stale} stale notification(s)")
            print("─────────────────────────────────────────────")
        finally:
            await self.stop()


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    observer = FactoryObserver()
    asyncio.run(observer.run())
