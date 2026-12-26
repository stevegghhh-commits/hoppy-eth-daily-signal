"""保存“地点 → 路由器 IP”记录，存在程序目录下的 places.json。"""
import json
import threading
import time
import uuid
from pathlib import Path


class Places:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.items = json.loads(self.path.read_text("utf-8")) if self.path.exists() else []

    def all(self):
        with self.lock:
            return list(self.items)

    def _save(self, items):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), "utf-8")
        tmp.replace(self.path)
        self.items = items

    def add(self, name, info):
        """保存当前位置；同名地点会更新为最新数据。"""
        item = {"id": uuid.uuid4().hex, "name": name, "time": time.time(),
                **{k: info.get(k) for k in ("gateway", "ip", "netmask", "ssid", "bssid")}}
        with self.lock:
            self._save([p for p in self.items if p["name"] != name] + [item])

    def delete(self, item_id):
        with self.lock:
            self._save([p for p in self.items if p["id"] != item_id])


def match(items, info):
    """返回 (地点名列表, 是否确定)。热点 MAC 相同才算确定，仅路由器 IP 相同只算可能。"""
    if not info:
        return [], False
    if info.get("bssid"):
        exact = [p["name"] for p in items if p["bssid"] == info["bssid"]]
        if exact:
            return exact, True
    return [p["name"] for p in items if p["gateway"] == info["gateway"]], False
