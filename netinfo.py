"""读取本机网络信息，兼容 Windows / macOS / Linux。只访问本机、默认网关和两个公共检测地址。"""
import http.client
import re
import socket
import subprocess
import sys
import time

import psutil

PORTAL_HOST, PORTAL_PATH = "connect.rom.miui.com", "/generate_204"
INTERNET_TARGET = ("223.5.5.5", 443)  # 阿里公共 DNS
IPV4 = r"\d+\.\d+\.\d+\.\d+"


def run(cmd, timeout=5):
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout, **flags)
        return p.returncode, p.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 1, b""


def parse_windows_route(text):
    """返回 (网关, 本机 IP)，多条默认路由时取跃点数最小的。"""
    rows = re.findall(rf"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+({IPV4})\s+({IPV4})\s+(\d+)", text, re.M)
    return min(rows, key=lambda r: int(r[2]))[:2] if rows else (None, None)


def parse_mac_route(text):
    """返回 (网关, 网卡名)。"""
    gw = re.search(rf"gateway:\s*({IPV4})", text)
    nic = re.search(r"interface:\s*(\S+)", text)
    return gw and gw[1], nic and nic[1]


def parse_linux_route(text):
    """解析 /proc/net/route，返回 (网关, 网卡名)。"""
    rows = [l.split() for l in text.splitlines()[1:]]
    rows = [r for r in rows if len(r) > 7 and r[1] == "00000000" and r[7] == "00000000" and r[2] != "00000000"]
    if not rows:
        return None, None
    r = min(rows, key=lambda r: int(r[6]))
    return socket.inet_ntoa(bytes.fromhex(r[2])[::-1]), r[0]


def parse_netsh(text, nic):
    """从 netsh wlan show interfaces 里取指定网卡的 (Wi-Fi 名称, 热点 MAC)。"""
    for block in re.split(r"\r?\n\s*\r?\n", text):
        if re.search(rf":\s*{re.escape(nic)}\s*$", block, re.M):
            ssid = re.search(r"^\s*SSID\s*:\s*(.+?)\s*$", block, re.M)
            bssid = re.search(r"BSSID\s*:\s*([0-9a-fA-F:]{17})", block)
            return ssid and ssid[1], bssid and bssid[1].lower()
    return None, None


def parse_iw(text):
    ssid = re.search(r"^\s*SSID:\s*(.+?)\s*$", text, re.M)
    bssid = re.search(r"Connected to ([0-9a-fA-F:]{17})", text)
    return ssid and ssid[1], bssid and bssid[1].lower()


def wifi(nic):
    """返回 (Wi-Fi 名称, 热点 MAC)；有线连接或系统不允许读取时为 (None, None)。"""
    if not nic:
        return None, None
    if sys.platform == "win32":
        return parse_netsh(run(["netsh", "wlan", "show", "interfaces"])[1].decode("oem", errors="ignore"), nic)
    if sys.platform == "linux":
        return parse_iw(run(["iw", "dev", nic, "link"])[1].decode(errors="ignore"))
    return None, None  # macOS 不向普通程序提供热点 MAC


def default_route():
    """返回当前上网所用的网卡信息；没有连接网络时返回 None。"""
    nic = local_ip = None
    if sys.platform == "win32":
        gateway, local_ip = parse_windows_route(run(["route", "print", "-4", "0.0.0.0"])[1].decode(errors="ignore"))
    elif sys.platform == "darwin":
        gateway, nic = parse_mac_route(run(["route", "-n", "get", "default"])[1].decode(errors="ignore"))
    else:
        try:
            with open("/proc/net/route") as f:
                gateway, nic = parse_linux_route(f.read())
        except OSError:
            gateway = None
    if not gateway:
        return None

    addrs = psutil.net_if_addrs()
    if nic is None:
        nic = next((n for n, items in addrs.items() if any(a.address == local_ip for a in items)), None)
    items = addrs.get(nic, [])
    ipv4 = next((a for a in items if a.family == socket.AF_INET), None)
    mac = next((a.address for a in items if a.family == psutil.AF_LINK), None)
    ssid, bssid = wifi(nic)
    stats = psutil.net_if_stats().get(nic)
    return {
        "gateway": gateway,
        "nic": nic,
        "ip": ipv4.address if ipv4 else local_ip,
        "netmask": ipv4.netmask if ipv4 else None,
        "mac": mac,
        "ssid": ssid,
        "bssid": bssid,
        "link_mbps": stats.speed if stats and stats.speed > 0 else None,
    }


def parse_ping(output):
    """从 ping 输出取延迟（毫秒），兼容中文 Windows；没有收到回复时返回 None。"""
    if b"ttl=" not in output.lower():  # Windows 在“无法访问”时也可能返回 0
        return None
    m = re.search(rb"[=<]\s*([\d.]+)\s*ms", output)
    return float(m[1]) if m else None


def ping(host):
    args = {"win32": ["-n", "1", "-w", "1000"], "darwin": ["-c", "1", "-W", "1000"]}
    return parse_ping(run(["ping", *args.get(sys.platform, ["-c", "1", "-W", "1"]), host], timeout=3)[1])


def tcp_latency(target=INTERNET_TARGET):
    start = time.perf_counter()
    try:
        with socket.create_connection(target, timeout=2):
            return round((time.perf_counter() - start) * 1000, 1)
    except OSError:
        return None


def http_status():
    """访问标准的联网检测地址：正常应返回 204，被校园网认证页劫持时会返回别的状态码。"""
    conn = http.client.HTTPConnection(PORTAL_HOST, timeout=3)
    try:
        conn.request("GET", PORTAL_PATH)
        return conn.getresponse().status
    except (OSError, http.client.HTTPException):
        return None
    finally:
        conn.close()


def classify(connected, status, latency):
    if not connected:
        return "disconnected"
    if status == 204:
        return "online"
    if status in (200, 301, 302, 303, 307, 308, 511):
        return "portal"
    return "online" if latency is not None else "offline"
