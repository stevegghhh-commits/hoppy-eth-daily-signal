import tempfile
import unittest
from pathlib import Path

import netinfo
from app import Monitor
from places import Places, match


class ParseTests(unittest.TestCase):
    def test_windows_route_prefers_lowest_metric(self):
        text = """网络目标        网络掩码          网关       接口   跃点数
          0.0.0.0          0.0.0.0       10.20.0.1      10.20.3.4     50
          0.0.0.0          0.0.0.0     192.168.1.1    192.168.1.8     25
"""
        self.assertEqual(netinfo.parse_windows_route(text), ("192.168.1.1", "192.168.1.8"))
        self.assertEqual(netinfo.parse_windows_route(""), (None, None))

    def test_mac_route(self):
        self.assertEqual(netinfo.parse_mac_route("    gateway: 10.0.0.1\n  interface: en0\n"), ("10.0.0.1", "en0"))

    def test_linux_route(self):
        text = "Iface Destination Gateway Flags RefCnt Use Metric Mask\nwlan0 00000000 0100A8C0 0003 0 0 600 00000000 0 0 0\n"
        self.assertEqual(netinfo.parse_linux_route(text), ("192.168.0.1", "wlan0"))

    def test_ping(self):
        zh = "来自 10.0.0.1 的回复: 字节=32 时间<1ms TTL=64".encode("gbk")
        self.assertEqual(netinfo.parse_ping(zh), 1)
        self.assertEqual(netinfo.parse_ping(b"64 bytes from 10.0.0.1: icmp_seq=0 ttl=64 time=3.25 ms"), 3.25)
        self.assertIsNone(netinfo.parse_ping("来自 10.0.0.9 的回复: 无法访问目标主机。".encode("gbk")))

    def test_classify(self):
        self.assertEqual(netinfo.classify(False, None, None), "disconnected")
        self.assertEqual(netinfo.classify(True, 204, None), "online")
        self.assertEqual(netinfo.classify(True, 302, 5), "portal")
        self.assertEqual(netinfo.classify(True, None, 5), "online")
        self.assertEqual(netinfo.classify(True, None, None), "offline")


class WifiTests(unittest.TestCase):
    def test_netsh(self):
        text = """
    名称                   : WLAN 2
    SSID                   : other
    BSSID                  : 11:11:11:11:11:11

    名称                   : WLAN
    物理地址               : aa:bb:cc:dd:ee:ff
    SSID                   : 校园网
    AP BSSID               : 12:34:56:78:9A:BC
"""
        self.assertEqual(netinfo.parse_netsh(text, "WLAN"), ("校园网", "12:34:56:78:9a:bc"))
        self.assertEqual(netinfo.parse_netsh(text, "以太网"), (None, None))

    def test_iw(self):
        self.assertEqual(netinfo.parse_iw("Connected to 12:34:56:78:9a:bc (on wlan0)\n\tSSID: campus\n"),
                         ("campus", "12:34:56:78:9a:bc"))
        self.assertEqual(netinfo.parse_iw("Not connected."), (None, None))


class PlacesTests(unittest.TestCase):
    def test_save_match_delete(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "places.json"
            p = Places(path)
            p.add("3 楼", {"gateway": "10.3.0.1", "bssid": "a"})
            p.add("4 楼", {"gateway": "10.3.0.1", "bssid": "b"})
            p.add("4 楼", {"gateway": "10.4.0.1", "bssid": "b"})
            items = Places(path).all()  # 重新读取文件
            self.assertEqual([i["name"] for i in items], ["3 楼", "4 楼"])
            self.assertEqual(match(items, {"gateway": "10.4.0.1", "bssid": "b"}), (["4 楼"], True))
            self.assertEqual(match(items, {"gateway": "10.3.0.1", "bssid": "z"}), (["3 楼"], False))
            self.assertEqual(match(items, None), ([], False))
            p.delete(items[0]["id"])
            self.assertEqual(len(Places(path).all()), 1)


class SpeedTests(unittest.TestCase):
    def test_rate_and_reset(self):
        m = Monitor()
        m.record_counters("a", 0, 1000, 100)
        m.record_counters("a", 2, 5000, 300)
        self.assertEqual((m.speed[-1]["down"], m.speed[-1]["up"]), (2000, 100))
        m.record_counters("a", 4, 0, 0)          # 计数器归零
        m.record_counters("b", 6, 999999, 9999)  # 切换网卡
        self.assertEqual(len(m.speed), 1)
        self.assertEqual(m.total, {"down": 4000, "up": 200})


if __name__ == "__main__":
    unittest.main()
