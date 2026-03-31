"""
GramNode — Serial Listener
===================================

Reads JSON data from ESP32 over USB Serial (COM port).
Auto-detects common USB-to-Serial chips (CP2102, CH340, FTDI).
Falls back to DEMO mode if no hardware is connected.
"""

import serial
import serial.tools.list_ports
import json
import time
import threading


# Known USB-to-Serial chip identifiers
ESP32_IDENTIFIERS = ['CP210', 'CH340', 'CH910', 'FTDI', 'Silicon Labs', 'USB Serial', 'USB-SERIAL', 'ESP32', 'Arduino']


def find_esp32_port():
    """Auto-detect the ESP32's COM port by matching USB chip names."""
    ports = serial.tools.list_ports.comports()

    for port in ports:
        desc = port.description.upper()
        for identifier in ESP32_IDENTIFIERS:
            if identifier.upper() in desc:
                print(f"[SERIAL] Auto-detected ESP32 on {port.device}: {port.description}")
                return port.device

    # Fallback: list all ports
    if ports:
        print("[SERIAL] Could not auto-detect ESP32. Available COM ports:")
        for port in ports:
            print(f"  → {port.device}: {port.description}")
        return ports[0].device

    return None


class SerialListener:
    """
    Listens to ESP32 serial data in a background daemon thread.

    Usage:
        listener = SerialListener(port='COM3', callback=process_scan)
        if listener.connect():
            listener.start()
    """

    def __init__(self, port=None, baud_rate=115200, callback=None):
        self.port        = port or find_esp32_port()
        self.baud_rate   = baud_rate
        self.callback    = callback
        self.serial_conn = None
        self.running     = False
        self.thread      = None

    def connect(self):
        """Establish serial connection to ESP32."""
        if not self.port:
            print("[SERIAL] No COM port found. Running in DEMO mode.")
            return False

        try:
            self.serial_conn = serial.Serial(
                port=self.port,
                baudrate=self.baud_rate,
                timeout=1,
            )
            time.sleep(2)  # Wait for ESP32 to reset after USB connection
            print(f"[SERIAL] Connected to {self.port} @ {self.baud_rate} baud")
            return True
        except serial.SerialException as e:
            print(f"[SERIAL] Connection failed: {e}")
            return False

    def start(self):
        """Start the background listener thread."""
        self.running = True
        self.thread = threading.Thread(target=self._listen_loop, daemon=True)
        self.thread.start()
        print("[SERIAL] Listener started — waiting for RFID scans...")

    def stop(self):
        """Stop listening and close the serial port."""
        self.running = False
        if self.serial_conn and self.serial_conn.is_open:
            self.serial_conn.close()
        print("[SERIAL] Listener stopped.")

    def _listen_loop(self):
        """Main loop: read serial data line-by-line and dispatch."""
        while self.running:
            try:
                if self.serial_conn and self.serial_conn.in_waiting:
                    raw = self.serial_conn.readline()
                    line = raw.decode('utf-8', errors='ignore').strip()
                    if line:
                        self._process_line(line)
                else:
                    time.sleep(0.05)  # 50ms poll interval
            except serial.SerialException:
                print("[SERIAL] Connection lost. Reconnecting in 3s...")
                time.sleep(3)
                self.connect()
            except Exception as e:
                print(f"[SERIAL] Error: {e}")
                time.sleep(1)

    def _process_line(self, line):
        """Parse a JSON line from ESP32 and invoke the callback."""
        try:
            data = json.loads(line)

            # Skip boot / status messages
            if 'status' in data or 'error' in data:
                print(f"[ESP32] {json.dumps(data)}")
                return

            # Validate required field
            if 'uid' not in data:
                print(f"[SERIAL] Skipping (no uid): {line}")
                return

            mode = data.get('mode', 'full')
            if mode == 'manual':
                print(f"[SERIAL] ◀ UID={data['uid']}  mode=manual (awaiting vitals from kiosk)")
            else:
                print(f"[SERIAL] ◀ UID={data['uid']}  HR={data.get('heart_rate')}  "
                      f"Temp={data.get('temperature')}  SpO2={data.get('spo2')}")

            if self.callback:
                self.callback(data)

        except json.JSONDecodeError:
            # Ignore non-JSON lines (e.g. Arduino debug prints)
            if line.strip():
                print(f"[SERIAL] (non-JSON) {line}")
