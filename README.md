# 🌊 EcoPulse: Real-Time Lake Water Quality & Pollution Monitoring System

**EcoPulse** is an IoT-based water quality monitoring and early-warning system designed to detect water pollution in real time (developed with a focus on urban water bodies such as Kengeri Lake). It continuously monitors key water parameters—**pH**, **Turbidity (NTU)**, and **Total Dissolved Solids (TDS in ppm)**—to provide instant visual, bilingual audio, and remote Telegram alerts when water quality crosses safe thresholds and when it recovers.

---

## ✨ Key Features

* **Multi-Parameter Water Sensing & Calibration:** Reads live analog pH probe values via Arduino over USB Serial, includes a two-point pH calibration and probe health monitor, and models Turbidity and TDS levels.
* **Built-In Simulation Mode (No Hardware Required):** If the Arduino is not connected via USB, the Python dashboard automatically switches to **Simulation Mode**, allowing you to test multiple pollution scenarios (normal, acidic spill, alkaline spill, high turbidity, high TDS) and execute all system functions identically to live hardware operation.
* **Smart Threshold, Alert & Recovery Logic:** Evaluates live readings against safe limits (`pH 6.5–8.5`, `Turbidity ≤ 5.0 NTU`, `TDS ≤ 1000 ppm`) to control a warning Red LED on Arduino `D7` and log timestamped events.
* **Two-Way Telegram Status Alerts (Anomaly & Resolution):** Automatically sends an immediate Telegram warning message when an anomaly is detected, and sends a follow-up confirmation message once the issue is resolved and water parameters return to normal.
* **Bilingual Voice Alerts:** Plays spoken hazard warnings in **English** and **Kannada** using `gTTS` and `pygame`.

---

## 📂 Repository Structure

```text
├── arduinoFirmware/
│   └── arduinoFirmware.ino      # Arduino sketch for pH sensor reading & D7 Red LED control
├── mainlogic.py                 # Main Python Streamlit dashboard, simulation, voice & Telegram logic
└── README.md                    # Project documentation
```

---

## 🛠️ Hardware & Software Requirements

### Hardware (Optional for Simulation Mode)
* Arduino Uno / Nano (connected via USB Serial)
* PH4502C Analog pH Sensor Module (connected to `A0`)
* 3mm Red Warning LED + 220Ω Resistor (connected to `D7` and `GND`)

### Software
* Python 3.8+
* Arduino IDE
* Python Libraries: `streamlit`, `pyserial`, `requests`, `pandas`, `gTTS`, `pygame`

---

## ⚙️ Configuration Before Running (Important)

For privacy and security reasons, **sensitive credentials have been removed** from the public repository. `mainlogic.py` reads your Telegram credentials from environment variables (`TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`).

### How to get your Telegram Credentials:
1. Open Telegram and message **[@BotFather](https://t.me)** to create a new bot and copy the **HTTP API Token**.
2. Message **[@userinfobot](https://t.me)** (or check your group chat ID) to get your **Chat ID**.

### Set the Environment Variables before running:
**On Windows (PowerShell):**
```powershell
\$env:TELEGRAM_BOT_TOKEN="YOUR_TELEGRAM_BOT_TOKEN_HERE"
\$env:TELEGRAM_CHAT_ID="YOUR_TELEGRAM_CHAT_ID_HERE"
```

**On macOS / Linux:**
```bash
export TELEGRAM_BOT_TOKEN="YOUR_TELEGRAM_BOT_TOKEN_HERE"
export TELEGRAM_CHAT_ID="YOUR_TELEGRAM_CHAT_ID_HERE"
```

---

## 🚀 How to Run the Project

### 1. Clone or Download the Repository
```bash
git clone https://github.com
cd EcoPulse
```

### 2. Install Python Dependencies
```bash
pip install streamlit pyserial requests pandas gTTS pygame
```

### 3. Upload Arduino Firmware (Skip if using Simulation Mode)
1. Open `arduinoFirmware.ino` in the **Arduino IDE**.
2. Select your **Board** and **COM Port**.
3. Click **Upload** and close the Arduino Serial Monitor so the port remains free for Python.

### 4. Launch the EcoPulse Dashboard
Run the Streamlit app from your terminal:
```bash
streamlit run mainlogic.py
```
* **With Arduino Connected:** Leave the port set to `Auto` (or enter your COM port) in the sidebar to stream live pH readings and control the D7 LED.
* **Without Arduino Connected:** The app automatically activates **Simulation Mode**—use the sidebar dropdown to test pollution scenarios, voice alerts, logging, and Telegram anomaly/recovery notifications without physical hardware.
