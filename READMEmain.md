# 🌊 EcoPulse: Real-Time Lake Water Quality & Pollution Monitoring System

**EcoPulse** is an IoT-based water quality monitoring and early-warning system designed to detect water pollution in real time (developed with a focus on urban water bodies such as Kengeri Lake). It continuously monitors key water parameters—**pH**, **Turbidity (NTU)**, and **Total Dissolved Solids (TDS in ppm)**—to provide instant visual, audio, and remote alerts when water quality crosses safe thresholds.

---

## ✨ Key Features

* **Multi-Parameter Water Sensing:** Tracks pH, Turbidity, and TDS in real time using Arduino-interfaced sensors.
* **Built-In Simulation Mode (No Hardware Required):** If the Arduino is not connected via USB, the Python dashboard automatically supports a **Simulation Mode** that generates realistic sensor readings and executes all system functions (threshold checks, event logging, dashboard updates, and Telegram alerts) identically to live hardware operation.
* **Smart Threshold & Alert Logic:** Evaluates live readings against safe water limits to trigger a **Safe / Warning** status, latching warning LEDs and playing instant audio alerts.
* **Real-Time Dashboard & Logging:** Built with Python and Streamlit to visualize live sensor metrics, log timestamped events, and review recent water quality history.
* **Remote Telegram Notifications:** Sends automated pollution alerts directly to a designated Telegram chat when unsafe water conditions are detected.

---

## 📂 Repository Structure

```text
├── ecopulse_firmware/
│   └── ecopulse_firmware.ino    # Arduino sketch for sensor acquisition & LED/alert control
├── app.py                       # Main Python Streamlit dashboard, simulation & Telegram logic
├── requirements.txt             # Required Python dependencies
└── README.md                    # Project documentation
```

---

## 🛠️ Hardware & Software Requirements

### Hardware (Optional for Simulation Mode)
* Arduino Uno / Nano (connected via USB Serial)
* Analog pH Sensor Module
* Turbidity Sensor
* TDS (Total Dissolved Solids) Sensor
* Warning Indicator LED / Buzzer

### Software
* Python 3.8+
* Arduino IDE
* Python Libraries: `streamlit`, `pyserial`, `requests` (and `pandas` if used for log display)

---

## ⚙️ Configuration Before Running (Important)

For privacy and security reasons, **sensitive credentials have been removed** from the public repository. Before running the main Python application, open `app.py` and enter your own Telegram Bot credentials:

```python
TELEGRAM_BOT_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN_HERE"
TELEGRAM_CHAT_ID = "YOUR_TELEGRAM_CHAT_ID_HERE"
```

### How to get your Telegram Credentials:
1. Open Telegram and message **[@BotFather](https://t.me)** to create a new bot and copy the **HTTP API Token**.
2. Message **[@userinfobot](https://t.me)** (or check your group chat ID) to get your **Chat ID**.
3. Paste both values into `app.py` before starting the dashboard.

---

## 🚀 How to Run the Project

### 1. Clone or Download the Repository
```bash
git clone https://github.com<your-username>/<your-repo-name>.git
cd <your-repo-name>
```

### 2. Install Python Dependencies
```bash
pip install streamlit pyserial requests
```

### 3. Upload Arduino Firmware (Skip if using Simulation Mode)
1. Open `ecopulse_firmware/ecopulse_firmware.ino` in the **Arduino IDE**.
2. Select your **Board** and **COM Port**.
3. Click **Upload** and close the Arduino Serial Monitor so the port remains free for Python.

### 4. Launch the EcoPulse Dashboard
Run the Streamlit app from your terminal:
```bash
streamlit run app.py
```
* **With Arduino Connected:** Select the active COM port in the dashboard to stream live sensor data.
* **Without Arduino Connected:** Enable/use **Simulation Mode** in the dashboard to test threshold triggers, data logging, and Telegram alerts without physical hardware.
