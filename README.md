# 🏥 GramNode — Community Health Kiosk

> **Offline-first, RFID-powered health monitoring for rural India**

GramNode is an integrated health kiosk system designed for Community Health Workers (CHWs) in underserved rural areas. It combines RFID patient identification, vital sign monitoring, AI-assisted triage, and disease prediction — all running on low-cost hardware with no internet dependency.

---

## ✨ Features

| Feature | Description |
|---|---|
| **RFID Patient ID** | Tap-to-identify patients via MFRC522 on ESP32 |
| **Vitals Monitoring** | Heart rate, temperature, SpO₂ input (manual or sensor) |
| **MEWS Triage** | Modified Early Warning Score with trend analysis |
| **Disease Prediction** | Rule-based symptom questionnaire + confidence scoring |
| **Dual Interface** | Patient-facing kiosk + admin/stakeholder dashboard |
| **Text-to-Speech** | Voice feedback for low-literacy patients |
| **Offline-First** | SQLite storage with cloud sync readiness |
| **Real-Time Updates** | WebSocket push for live dashboard |

---

## 🏗️ Architecture

```
┌─────────────────────┐       Serial/USB       ┌──────────────────┐
│   ESP32 + MFRC522   │ ──────────────────────► │  Flask Backend   │
│   (RFID Scanner)    │                         │                  │
│   + Push Button     │                         │  • REST API      │
│   + Status LEDs     │                         │  • WebSocket     │
└─────────────────────┘                         │  • Triage Engine │
                                                │  • Predictor     │
                                                │  • SQLite DB     │
                                                └────────┬─────────┘
                                                         │
                                          ┌──────────────┼──────────────┐
                                          ▼                             ▼
                                   ┌─────────────┐              ┌─────────────┐
                                   │ Patient     │              │ Admin       │
                                   │ Kiosk UI    │              │ Dashboard   │
                                   │ /kiosk      │              │ /           │
                                   └─────────────┘              └─────────────┘
```

---

## 📂 Project Structure

```
CommNet/
├── backend/
│   ├── app.py                # Main Flask + SocketIO server
│   ├── database.py           # SQLite ORM & patient data layer
│   ├── triage.py             # MEWS scoring & trend analysis
│   ├── predictor.py          # Symptom-based disease prediction
│   ├── serial_listener.py    # ESP32 serial communication
│   └── requirements.txt      # Python dependencies
├── firmware/
│   └── gramnode_rfid/
│       └── gramnode_rfid.ino  # ESP32 + MFRC522 Arduino firmware
├── static/
│   ├── css/
│   │   ├── kiosk.css         # Patient kiosk styles
│   │   └── dashboard.css     # Admin dashboard styles
│   └── js/
│       ├── kiosk.js          # Kiosk state machine & UI logic
│       ├── dashboard.js      # Dashboard real-time updates
│       └── tts.js            # Web Speech API voice feedback
├── templates/
│   ├── kiosk.html            # Patient-facing kiosk page
│   └── dashboard.html        # Admin/stakeholder dashboard
├── db_view.py                # Utility: view database contents
├── db_edit.py                # Utility: edit database records
├── .gitignore
├── LICENSE
└── README.md
```

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.9+**
- **ESP32 Dev Board** + MFRC522 RFID module (optional for demo mode)
- **Arduino IDE** with ESP32 board support (for firmware upload)

### 1. Clone & Install

```bash
git clone https://github.com/Ad1thh/CommNet.git
cd CommNet
pip install -r backend/requirements.txt
```

### 2. Run the Server

```bash
# Auto-detect ESP32 serial port
python backend/app.py

# Or specify a port explicitly
python backend/app.py COM3
```

### 3. Access the Interfaces

| Interface | URL |
|---|---|
| Patient Kiosk | [http://localhost:5000/kiosk](http://localhost:5000/kiosk) |
| Admin Dashboard | [http://localhost:5000/](http://localhost:5000/) |

> **No ESP32?** The kiosk includes a simulate flow for demoing without hardware.

---

## ⚡ ESP32 Firmware Setup

1. Open `firmware/gramnode_rfid/gramnode_rfid.ino` in Arduino IDE
2. Install required libraries: `MFRC522`, `ArduinoJson`
3. Select **ESP32 Dev Module** as board
4. Update pin definitions if using custom wiring
5. Upload and open Serial Monitor at **115200 baud**

### Default Wiring (ESP32 VSPI)

| MFRC522 Pin | ESP32 Pin |
|---|---|
| SDA (SS) | GPIO 5 |
| SCK | GPIO 18 |
| MOSI | GPIO 23 |
| MISO | GPIO 19 |
| RST | GPIO 27 |

---

## 🧠 Triage System

The triage engine uses a **Modified Early Warning Score (MEWS)** system:

| Risk Level | MEWS Score | Action |
|---|---|---|
| 🟢 GREEN | 0–2 | Routine — self-care advice |
| 🟡 YELLOW | 3–4 | Observe — schedule follow-up |
| 🔴 RED | 5+ | Critical — escalate to PHC |

**Trend Analysis**: Compares current vitals against the last 3 visits to detect deterioration patterns, which can escalate risk level even with normal single-reading scores.

---

## 📡 API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/stats` | Dashboard aggregate statistics |
| `GET` | `/api/patients` | List all patients |
| `GET` | `/api/patient/<uid>` | Patient details + history |
| `POST` | `/api/patient/<uid>/update` | Update patient info |
| `DELETE` | `/api/patient/<uid>/delete` | Delete patient + records |
| `POST` | `/api/simulate` | Simulate RFID scan |
| `POST` | `/api/process_vitals` | Submit manual vitals |
| `POST` | `/api/symptom_questions` | Get symptom questionnaire |
| `POST` | `/api/predict` | Run disease prediction |

---

## 🛠️ Tech Stack

- **Backend**: Python, Flask, Flask-SocketIO
- **Frontend**: HTML5, CSS3, Vanilla JavaScript
- **Database**: SQLite (offline-first)
- **Hardware**: ESP32, MFRC522 RFID, Push button, LEDs
- **Firmware**: Arduino C++ (PlatformIO compatible)
- **Voice**: Web Speech API (TTS)

---

## 📄 License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.

---

<p align="center">
  Built with ❤️ for rural healthcare
</p>
