from datetime import datetime, timedelta, timezone
import json
import socket
import time
from typing import Any, Dict, Optional
from xml.sax.saxutils import escape

class CotSender:
    """
    Sends CoT packets over UDP multicast, with
    per-id throttling as the dronetag sensors emit a lot faster than TAK
    can handle
    """
    def __init__(
        self,
        addr: str,
        port: int,
        min_interval: float = 1.0,
        ttl: int = 1,
        multicast_if: Optional[str] = None,
    ) -> None:
        self.addr = addr
        self.port = port
        self.min_interval = min_interval
        self._last_sent: Dict[str, float] = {}
        self._sock = self._create_socket(ttl, multicast_if)

    @staticmethod
    def _create_socket(ttl: int, multicast_if: Optional[str]) -> socket.socket:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, ttl)
        if multicast_if:
            sock.setsockopt(
                socket.IPPROTO_IP,
                socket.IP_MULTICAST_IF,
                socket.inet_aton(multicast_if),
            )
        sock.setblocking(False)
        return sock

    def _should_send(self, msg_id: str) -> bool:
        now = time.monotonic()
        last = self._last_sent.get(msg_id)
        return last is None or (now - last) >= self.min_interval

    def send(self, uid: str, cot_xml: str) -> None:
        try:
            self._sock.sendto(cot_xml.encode("utf-8"), (self.addr, self.port))
            self._last_sent[uid] = time.monotonic()
            return True
        except (BlockingIOError, OSError) as e:
            print(f"CoT send failed for {uid}: {e}")
            return False

    def emit(self, data: dict) -> None:
        try:
            # parse here so we can get the uid
            odid = data.get("odid", {})
            basic_id = (odid.get("BasicID", [{}]) or [{}])[0]
            uid = basic_id.get("UASID") or data.get("mac", "unknown_dev")

            # return early and dont bother parsing the cot if we arent going to send it
            if not self._should_send(uid):
                return 
        
            cot_xml = self.odid_to_cot(data)
        except Exception as e:
            print(f"CoT conversion failed for {uid}: {e}")
            return False
        return self.send(uid, cot_xml)

    def close(self) -> None:
        self._sock.close()
    
    def odid_to_cot(self, data: dict[str,Any], stale_seconds=30) -> str:
        odid = data.get("odid", {})
        location = odid.get("Location", {}) or {}
        basic_id = (odid.get("BasicID", [{}]) or [{}])[0]

        uid = basic_id.get("UASID") or data.get("mac", "unknown_dev")

        ts = location.get("Timestamp")
        # todo
        dt = datetime.now(timezone.utc)
        time_iso = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        stale_iso = (dt + timedelta(seconds=stale_seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")

        used_top = {"odid", "tech", "rssi", "msg_type"}
        used_odid = {"BasicID", "Location"}
        used_location = {
            "Timestamp",
            "Latitude",
            "Longitude",
            "AltitudeGeo",
            "HorizAccuracy",
            "VertAccuracy",
            "SpeedHorizontal",
            "Direction",
        }

        leftovers = {k: v for k, v in data.items() if k not in used_top}
        odid_extra = {k: v for k, v in odid.items() if k not in used_odid}
        location_extra = {k: v for k, v in location.items() if k not in used_location}
        basic_id_extra = {k: v for k, v in basic_id.items() if k != "UASID"}

        if odid_extra:
            leftovers["odid_extra"] = odid_extra
        if location_extra:
            leftovers["location_extra"] = location_extra
        if basic_id_extra:
            leftovers["basic_id_extra"] = basic_id_extra

        remarks = f"Tech: {data.get('tech')}, RSSI: {data.get('rssi')}, MsgType: {data.get('msg_type')}"
        if leftovers:
            remarks = f"{remarks}, Extra: {json.dumps(leftovers, separators=(',', ':'), default=str)}"

        lat = location.get("Latitude", 0.0)
        lon = location.get("Longitude", 0.0)
        hae = location.get("AltitudeGeo", 0.0)
        ce = location.get("HorizAccuracy", 999999)
        le = location.get("VertAccuracy", 999999)
        speed = location.get("SpeedHorizontal", 0.0)
        course = location.get("Direction", 0.0)

        cot_event = (
            f'<event version="2.0" uid="{escape(str(uid))}" type="a-f-A" how="m-g" '
            f'time="{time_iso}" start="{time_iso}" stale="{stale_iso}">'
            f'<point lat="{lat}" lon="{lon}" hae="{hae}" ce="{ce}" le="{le}"/>'
            f'<detail><track speed="{speed}" course="{course}"/>'
            f'<contact callsign="UA-{escape(str(uid)[-6:])}"/>'
            f'<remarks>{escape(remarks)}</remarks>'
            f'</detail></event>'
        )
        print(cot_event)
        return cot_event
