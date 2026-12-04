#!/usr/bin/env python3
"""
IT Hardware Ops - Windows 10/11 Local Server & Mobile Wi-Fi Sync
Zero external dependencies (uses Python 3 standard library + SQLite3).
"""
import hmac
import json
import secrets
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import webbrowser
from contextlib import closing
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
import urllib.request

PORT = int(os.environ.get("ITHW_PORT", "8765"))
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
DB_PATH = os.path.join(DATA_DIR, "it_hardware_data.db")


DB_LOCK = threading.Lock()
MAX_STATE_BYTES = 50 * 1024 * 1024
MAX_SMALL_BYTES = 64 * 1024
STATIC_FILES = {"index.html", "manifest.json", "sw.js", "app_icon_192.png", "app_icon_512.png", "app_icon.ico"}


def _db():
    return closing(sqlite3.connect(DB_PATH, timeout=10))


def init_db():
    with DB_LOCK, _db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                payload TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def read_state():
    with DB_LOCK, _db() as conn:
        row = conn.execute("SELECT payload FROM app_state WHERE id = 1").fetchone()
    if row and row[0]:
        try:
            return json.loads(row[0])
        except ValueError:
            return None
    return None


def write_state(payload_dict):
    now = str(payload_dict.get("lastUpdated", ""))
    with DB_LOCK, _db() as conn:
        conn.execute(
            """
            INSERT INTO app_state (id, payload, updated_at)
            VALUES (1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at
            """,
            (json.dumps(payload_dict, ensure_ascii=False), now),
        )
        conn.commit()


def get_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"




SMS_CONFIG_PATH = os.path.join(DATA_DIR, "sms_config.json")
OTP_STORE = {}  # userId -> {"code": str, "expiresAt": float, "tries": int}
OTP_LAST_SENT = {}  # userId -> timestamp (rate limit)
OTP_LOCK = threading.Lock()


def load_sms_config():
    if os.path.exists(SMS_CONFIG_PATH):
        try:
            with open(SMS_CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return None


def save_sms_config(provider, api_key):
    with open(SMS_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump({"provider": provider, "apiKey": api_key}, f, indent=2)


def send_real_sms_otp(mobile, code):
    cfg = load_sms_config()
    if not cfg or not cfg.get("apiKey"):
        return False, "SMS Gateway API key not configured. Admin must save a Fast2SMS / 2Factor.in API key in Teams & Modules."
    digits = "".join(ch for ch in str(mobile or "") if ch.isdigit())
    if len(digits) < 10:
        return False, "Invalid mobile number registered for this user."
    ten_digit = digits[-10:]
    provider = (cfg.get("provider") or "fast2sms").lower()
    api_key = cfg["apiKey"].strip()

    try:
        if provider == "fast2sms":
            payload = json.dumps({
                "route": "q",
                "message": f"Your Asset Management password reset OTP is {code}. Valid for 5 minutes.",
                "language": "english",
                "flash": 0,
                "numbers": ten_digit,
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://www.fast2sms.com/dev/bulkV2",
                data=payload,
                headers={"authorization": api_key, "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as r:
                res = json.loads(r.read().decode("utf-8"))
                if res.get("return"):
                    return True, "Sent via Fast2SMS"
                return False, str(res.get("message") or "Fast2SMS rejected the request")

        if provider == "2factor":
            url = f"https://2factor.in/API/V1/{api_key}/SMS/+91{ten_digit}/{code}"
            with urllib.request.urlopen(url, timeout=10) as r:
                res = json.loads(r.read().decode("utf-8"))
                if str(res.get("Status", "")).lower() == "success":
                    return True, "Sent via 2Factor.in"
                return False, str(res.get("Details") or "2Factor.in failed")

        if provider == "webhook":
            payload = json.dumps({"mobile": ten_digit, "otp": code, "message": f"Asset Management OTP: {code}"}).encode("utf-8")
            req = urllib.request.Request(api_key, data=payload, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=10) as r:
                return (200 <= r.status < 300), "Sent via Webhook"
    except Exception as exc:
        return False, f"SMS delivery failed: {exc}"

    return False, "Unsupported SMS provider"


def lookup_oem_warranty(serial, brand=""):
    serial = (serial or "").strip().upper()
    if not serial:
        return {"found": False, "reason": "Empty serial"}

    # 1. Check local SQLite state first
    st = read_state()
    if st and isinstance(st.get("assets"), list):
        for a in st["assets"]:
            if str(a.get("serial", "")).strip().upper() == serial:
                return {
                    "found": True,
                    "source": "Local Windows SQLite",
                    "model": a.get("name", ""),
                    "purchaseDate": a.get("purchaseDate", ""),
                    "warrantyDate": a.get("warrantyDate", ""),
                }

    # 2. Try Lenovo public product warranty JSON (works on Windows PC with internet)
    b = (brand or "").lower()
    lenovo_prefixes = ("PG", "PF", "PC", "MP", "MJ", "PW", "LR", "R9", "R8", "YX", "L3", "S4")
    if b == "lenovo" or (len(serial) == 8 and serial.startswith(lenovo_prefixes)):
        try:
            url = f"https://pcsupport.lenovo.com/us/en/api/v4/mse/getproducts?productId={serial}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                items = json.loads(r.read().decode("utf-8"))
                if isinstance(items, list) and items:
                    model_name = items[0].get("Name", "")
                    prod_id = items[0].get("Id", "")
                    # Attempt Lenovo warranty info endpoint
                    w_url = f"https://pcsupport.lenovo.com/us/en/products/{prod_id}/warranty"
                    return {
                        "found": bool(model_name),
                        "source": "Lenovo Support",
                        "model": model_name,
                        "purchaseDate": "",
                        "warrantyDate": "",
                        "portalUrl": w_url,
                    }
        except Exception:
            pass

    return {"found": False, "reason": "OEM portal requires direct browser check or partner API key"}


class MaintenanceHandler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        '.js': 'application/javascript',
        '.mjs': 'application/javascript',
        '.json': 'application/json',
        '.webmanifest': 'application/manifest+json',
    }
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def _send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _route(self):
        return urlparse(self.path).path

    def _is_local(self):
        return self.client_address[0] in ("127.0.0.1", "::1")

    def _read_json(self, limit=MAX_SMALL_BYTES):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("Bad Content-Length")
        if length <= 0 or length > limit:
            raise ValueError("Request body missing or too large")
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON object expected")
        return data

    def _static_guard(self):
        """Serve only the app files. Never expose the DB, sms_config.json or source."""
        route = self._route()
        if route in ("", "/"):
            self.path = "/index.html"
            return True
        name = route.lstrip("/")
        if name in STATIC_FILES:
            self.path = "/" + name
            return True
        self.send_error(404)
        return False

    def do_HEAD(self):
        if self._static_guard():
            super().do_HEAD()

    def do_GET(self):
        route = self._route()
        if route == "/api/state":
            state = read_state()
            self._send_json(state if state is not None else {})
            return
        if route == "/api/warranty-lookup":
            qs = parse_qs(urlparse(self.path).query)
            self._send_json(lookup_oem_warranty(qs.get("serial", [""])[0], qs.get("brand", [""])[0]))
            return
        if route == "/api/network-info":
            ip = get_lan_ip()
            self._send_json({
                "localUrl": f"http://localhost:{PORT}",
                "mobileUrl": f"http://{ip}:{PORT}",
                "dbPath": DB_PATH if self._is_local() else "",
            })
            return
        if self._static_guard():
            super().do_GET()

    def do_POST(self):
        route = self._route()
        try:
            if route == "/api/state":
                data = self._read_json(MAX_STATE_BYTES)
                write_state(data)
                self._send_json({"ok": True})
                return
            if route == "/api/sms-config":
                if not self._is_local():
                    self._send_json({"ok": False, "error": "SMS settings can only be changed on the PC running the server."}, status=403)
                    return
                data = self._read_json()
                save_sms_config(str(data.get("provider", "fast2sms")), str(data.get("apiKey", "")))
                self._send_json({"ok": True})
                return
            if route == "/api/send-otp":
                data = self._read_json()
                uid, mob = str(data.get("userId", "")), str(data.get("mobile", ""))
                with OTP_LOCK:
                    if time.time() - OTP_LAST_SENT.get(uid, 0) < 60:
                        self._send_json({"ok": False, "error": "Please wait 60 seconds before requesting another OTP."}, status=429)
                        return
                    OTP_LAST_SENT[uid] = time.time()
                code = str(secrets.randbelow(900000) + 100000)
                ok, msg = send_real_sms_otp(mob, code)
                if not ok:
                    self._send_json({"ok": False, "error": msg}, status=400)
                    return
                with OTP_LOCK:
                    OTP_STORE[uid] = {"code": code, "expiresAt": time.time() + 300, "tries": 0}
                self._send_json({"ok": True, "message": msg})
                return
            if route == "/api/verify-otp":
                data = self._read_json()
                uid = str(data.get("userId", ""))
                entered = str(data.get("code", "")).strip()
                with OTP_LOCK:
                    rec = OTP_STORE.get(uid)
                    if not rec:
                        err = "No active OTP. Please request again."
                    elif time.time() > rec["expiresAt"]:
                        OTP_STORE.pop(uid, None)
                        err = "OTP expired. Please request a new OTP."
                    elif rec["tries"] >= 5:
                        OTP_STORE.pop(uid, None)
                        err = "Too many attempts. Please request a new OTP."
                    elif not hmac.compare_digest(entered, rec["code"]):
                        rec["tries"] += 1
                        err = "Incorrect 6-digit OTP."
                    else:
                        OTP_STORE.pop(uid, None)
                        err = None
                if err:
                    self._send_json({"ok": False, "error": err}, status=400)
                else:
                    self._send_json({"ok": True})
                return
        except (ValueError, UnicodeDecodeError) as exc:
            self._send_json({"ok": False, "error": str(exc)}, status=400)
            return
        except Exception as exc:  # keep the server alive on unexpected errors
            self._send_json({"ok": False, "error": f"Server error: {exc}"}, status=500)
            return
        self.send_error(404)

    def log_message(self, format, *args):
        # Keep Windows console clean
        pass


def open_windows_app_window(url):
    time.sleep(0.7)
    if sys.platform.startswith("win"):
        edge_paths = [
            os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
            os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
            shutil.which("msedge"),
            shutil.which("chrome"),
        ]
        for exe in edge_paths:
            if exe and os.path.exists(exe):
                subprocess.Popen([exe, f"--app={url}", "--window-size=1280,820"])
                return
    webbrowser.open(url)


def main():
    init_db()
    lan_ip = get_lan_ip()
    local_url = f"http://localhost:{PORT}"
    mobile_url = f"http://{lan_ip}:{PORT}"

    print("=" * 60)
    print("  IT Hardware Ops - Windows 10/11 Maintenance Server")
    print("=" * 60)
    print(f"  Windows App URL : {local_url}")
    print(f"  Mobile Wi-Fi URL: {mobile_url}")
    print(f"  SQLite Database : {DB_PATH}")
    print("-" * 60)
    print("  Keep this window open while using Mobile Wi-Fi Sync.")
    print("  Press Ctrl+C to stop the server.")
    print("=" * 60)

    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_windows_app_window, args=(local_url,), daemon=True).start()

    server = ThreadingHTTPServer(("0.0.0.0", PORT), MaintenanceHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
        server.server_close()


if __name__ == "__main__":
    main()
