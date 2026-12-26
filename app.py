"""校园网监测面板：python app.py，然后打开 http://127.0.0.1:8765"""
import argparse
import json
import threading
import time
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil

import netinfo

PAGE = Path(__file__).parent / "static" / "index.html"
HISTORY_SECONDS = 600
SPEED_INTERVAL = 2
PROBE_INTERVAL = 5
LOSS_WINDOW = 60  # 用最近 60 次探测（约 5 分钟）计算丢包


class Monitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.started = time.time()
        self.info = None
        self.state = "checking"
        self.total = {"down": 0, "up": 0}
        self.speed = deque(maxlen=HISTORY_SECONDS // SPEED_INTERVAL)
        self.latency = deque(maxlen=HISTORY_SECONDS // PROBE_INTERVAL)
        self._last = None  # (网卡, 时刻, 收字节, 发字节)

    def record_counters(self, nic, now, recv, sent):
        """根据累计计数器算网速。换网卡或计数器归零时重新开始，不产生假的尖峰。"""
        last, self._last = self._last, (nic, now, recv, sent)
        if not last or last[0] != nic or recv < last[2] or sent < last[3] or now <= last[1]:
            return
        dt, down, up = now - last[1], recv - last[2], sent - last[3]
        with self.lock:
            self.total["down"] += down
            self.total["up"] += up
            self.speed.append({"t": time.time(), "down": down / dt, "up": up / dt})

    def sample_speed(self):
        info = self.info
        counters = psutil.net_io_counters(pernic=True).get(info["nic"]) if info else None
        if counters:
            self.record_counters(info["nic"], time.monotonic(), counters.bytes_recv, counters.bytes_sent)
        else:
            self._last = None

    def probe(self):
        info = netinfo.default_route()
        self.info = info  # 先更新，让网速采样不用等探测结束
        gateway = netinfo.ping(info["gateway"]) if info else None
        internet = netinfo.tcp_latency() if info else None
        state = netinfo.classify(bool(info), netinfo.http_status() if info else None, internet)
        with self.lock:
            self.state = state
            self.latency.append({"t": time.time(), "gateway": gateway, "internet": internet})

    def snapshot(self):
        with self.lock:
            latency = list(self.latency)
            recent = latency[-LOSS_WINDOW:]
            return {
                "now": time.time(),
                "started": self.started,
                "state": self.state,
                "info": self.info,
                "total": dict(self.total),
                "loss": {k: 100 * sum(p[k] is None for p in recent) / len(recent) if recent else None
                         for k in ("gateway", "internet")},
                "speed": list(self.speed),
                "latency": latency,
            }

    def start(self):
        for fn, interval in ((self.probe, PROBE_INTERVAL), (self.sample_speed, SPEED_INTERVAL)):
            threading.Thread(target=self._loop, args=(fn, interval), daemon=True).start()

    @staticmethod
    def _loop(fn, interval):
        while True:
            begin = time.monotonic()
            try:
                fn()
            except Exception as e:  # 单次采样失败不应让监测停止
                print(f"采样出错：{e!r}")
            time.sleep(max(0.2, interval - (time.monotonic() - begin)))


def make_handler(monitor):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            # 只接受本机地址，防止恶意网页借 DNS 重绑定读取数据
            if self.headers.get("Host", "").rsplit(":", 1)[0] not in ("127.0.0.1", "localhost"):
                return self.reply(403, "text/plain", b"forbidden")
            if self.path == "/":
                return self.reply(200, "text/html; charset=utf-8", PAGE.read_bytes())
            if self.path == "/api/status":
                return self.reply(200, "application/json", json.dumps(monitor.snapshot()).encode())
            self.reply(404, "text/plain", b"not found")

        def reply(self, code, ctype, body):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description="校园网监测面板")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    args = parser.parse_args()

    monitor = Monitor()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(monitor))
    monitor.start()
    url = f"http://127.0.0.1:{args.port}"
    print(f"校园网监测面板：{url}（按 Ctrl+C 退出）")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
