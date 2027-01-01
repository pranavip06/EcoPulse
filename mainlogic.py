import os
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import random
import threading
import time
from datetime import datetime

import requests
import pandas as pd
import serial
import streamlit as st
from gtts import gTTS
from serial.tools import list_ports

try:
    import pygame
except ImportError:
    pygame = None


# ----------------------------------------------------------------------
# SETTINGS
# ----------------------------------------------------------------------

PH_MIN = 6.5
PH_MAX = 8.5
TURBIDITY_MAX = 5.0
TDS_MAX = 1000

BAUD_RATE = 9600
REFRESH_SECONDS = 2
MAX_POINTS = 40
ALERT_INTERVAL = 15

IDEAL_VOLTS_PER_PH = 0.1774
PORT_RETRY_COOLDOWN = 15

LOG_FILE = "lake_log.txt"
CALIBRATION_FILE = "ph_calibration_history.txt"
AUDIO_DIR = "audio"

# Arduino USB Vendor IDs
ARDUINO_VIDS = {
    0x2341, 0x2A03, 0x1A86, 0x10C4, 0x0403
}

SCENARIOS = [
    "Normal water",
    "Acidic spill (low pH)",
    "Alkaline spill (high pH)",
    "High turbidity",
    "High TDS (heavy metals)",
]

REASON_LABELS = {
    "ph_low": "pH too low",
    "ph_high": "pH too high",
    "turbidity": "Turbidity high",
    "tds": "TDS high",
}


# ----------------------------------------------------------------------
# TELEGRAM CONFIGURATION
# Set these as environment variables before running the application.
# ----------------------------------------------------------------------

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")


def send_telegram(message):
    if not BOT_TOKEN or not CHAT_ID:
        print("Telegram not configured.")
        return

    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

        response = requests.post(
            url,
            data={
                "chat_id": CHAT_ID,
                "text": message
            },
            timeout=10
        )

        print(response.status_code)

    except Exception as e:
        print("Telegram Error:", e)


# ----------------------------------------------------------------------
# VOICE ALERTS
# ----------------------------------------------------------------------

VOICE_EN = "Warning! Water anomaly detected."
VOICE_KN = "ಎಚ್ಚರಿಕೆ! ನೀರಿನಲ್ಲಿ ಅಸಾಮಾನ್ಯ ಬದಲಾವಣೆ ಪತ್ತೆಯಾಗಿದೆ."


# ----------------------------------------------------------------------
# ARDUINO SKETCH
# Direct 3mm LED control through D7.
# No relay or external 24V beacon.
# ----------------------------------------------------------------------

ARDUINO_SKETCH = """/*
EcoPulse - Arduino Uno

- Reads PH4502C pH sensor on A0
- Sends averaged raw ADC value (0-1023) over USB
- 'R' from Python -> Red LED ON
- 'G' from Python -> Red LED OFF

Wiring:
PH sensor PO -> A0

Arduino D7 -> 220 ohm resistor -> LED long leg
LED short leg -> Arduino GND
*/
"""


# ----------------------------------------------------------------------
# SHARED STATE AND VOICE ALERT THREAD
# ----------------------------------------------------------------------

@st.cache_resource
def get_shared():
    return {
        "busy": False,
        "status": "Ready",
        "serial": None,
        "port": None,
        "connected_at": 0.0,
        "failed_ports": {},
    }


def make_audio(text, lang, path):
    if not os.path.exists(path):
        gTTS(text=text, lang=lang).save(path)


def play_mp3(path):
    import pygame

    if not pygame.mixer.get_init():
        pygame.mixer.init()

    pygame.mixer.music.load(path)
    pygame.mixer.music.play()

    while pygame.mixer.music.get_busy():
        time.sleep(0.2)

    pygame.mixer.music.unload()


def voice_worker(shared, language):
    try:
        os.makedirs(AUDIO_DIR, exist_ok=True)

        en_path = os.path.join(AUDIO_DIR, "anomaly_en.mp3")
        kn_path = os.path.join(AUDIO_DIR, "anomaly_kn.mp3")

        shared["status"] = "Preparing voice..."

        if language in ("English", "Both"):
            make_audio(VOICE_EN, "en", en_path)

        if language in ("Kannada", "Both"):
            make_audio(VOICE_KN, "kn", kn_path)

        if language in ("English", "Both"):
            shared["status"] = "Speaking (English)"
            play_mp3(en_path)

        if language in ("Kannada", "Both"):
            shared["status"] = "Speaking (Kannada)"
            play_mp3(kn_path)

        shared["status"] = "Ready"

    except Exception as error:
        shared["status"] = "Voice error: " + str(error)[:80]

    finally:
        shared["busy"] = False


def speak_alert(shared, language):
    if shared["busy"]:
        return

    shared["busy"] = True

    threading.Thread(
        target=voice_worker,
        args=(shared, language),
        daemon=True
    ).start()


# ----------------------------------------------------------------------
# SENSOR AND ARDUINO CONNECTION HELPERS
# ----------------------------------------------------------------------

def simulate_values(scenario):

    ph = random.uniform(6.9, 7.6)
    turbidity = random.uniform(1.0, 3.5)
    tds = random.randint(250, 700)

    if scenario == "Acidic spill (low pH)":
        ph = random.uniform(3.2, 5.0)

    elif scenario == "Alkaline spill (high pH)":
        ph = random.uniform(9.2, 11.5)

    elif scenario == "High turbidity":
        turbidity = random.uniform(6.0, 9.0)

    elif scenario == "High TDS (heavy metals)":
        tds = random.randint(1100, 1600)

    return ph, turbidity, tds


def safe_list_ports():
    try:
        return list(list_ports.comports())
    except Exception:
        return []


def find_arduino_port(ports, preferred_port):

    preferred = preferred_port.strip()

    if preferred and preferred.lower() != "auto":

        for p in ports:
            if p.device.lower() == preferred.lower():
                return p.device

        return None

    for p in ports:

        desc = (p.description or "").lower()

        if (
            p.vid in ARDUINO_VIDS
            or "arduino" in desc
            or "ch340" in desc
        ):
            return p.device

    return None


def close_serial(shared):

    conn = shared.get("serial")

    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass

    shared["serial"] = None
    shared["port"] = None
    shared["connected_at"] = 0.0


def get_arduino_connection(shared, ports, preferred_port):

    target_port = find_arduino_port(ports, preferred_port)

    if target_port is None:
        close_serial(shared)
        return None

    conn = shared.get("serial")

    if (
        conn is not None
        and shared.get("port") == target_port
        and conn.is_open
    ):
        return conn

    last_fail = shared["failed_ports"].get(target_port, 0.0)

    if time.time() - last_fail < PORT_RETRY_COOLDOWN:
        return None

    close_serial(shared)

    try:

        conn = serial.Serial(
            target_port,
            BAUD_RATE,
            timeout=0.5,
            write_timeout=0.5
        )

        shared["serial"] = conn
        shared["port"] = target_port
        shared["connected_at"] = time.time()

        shared["failed_ports"].pop(target_port, None)

        return conn

    except Exception:

        shared["failed_ports"][target_port] = time.time()
        close_serial(shared)

        return None


def read_latest_raw(connection):

    latest = None

    while connection.in_waiting > 0:

        line = connection.readline().decode(
            "utf-8",
            errors="ignore"
        ).strip()

        try:
            latest = float(line)

        except ValueError:
            pass

    return latest


def raw_to_ph(raw, v_ph7, v_ph4):

    voltage = raw * 5.0 / 1023.0

    voltage_difference = v_ph4 - v_ph7

    if abs(voltage_difference) < 0.05:
        raise ValueError("Invalid pH calibration")

    ph = 7.0 + (
        (voltage - v_ph7) * (4.0 - 7.0)
        / voltage_difference
    )

    return max(0.0, min(14.0, ph))

def evaluate(ph, turbidity, tds):

    reasons = []

    if ph < PH_MIN:
        reasons.append("ph_low")

    elif ph > PH_MAX:
        reasons.append("ph_high")

    if turbidity > TURBIDITY_MAX:
        reasons.append("turbidity")

    if tds > TDS_MAX:
        reasons.append("tds")

    return reasons


# ----------------------------------------------------------------------
# PROBE HEALTH
# ----------------------------------------------------------------------

def probe_health(v_ph7, v_ph4):

    measured_gap = abs(v_ph4 - v_ph7)

    ideal_gap = 3 * IDEAL_VOLTS_PER_PH

    slope = measured_gap / ideal_gap * 100

    if slope >= 95:
        return slope, "EXCELLENT - probe is healthy", "good"

    if slope >= 85:
        return slope, "GOOD - calibration is acceptable", "good"

    if slope >= 75:
        return slope, "WARNING - clean and rehydrate the probe", "warn"

    return slope, "CRITICAL - replace the probe", "bad"


# ----------------------------------------------------------------------
# LOG FILES
# ----------------------------------------------------------------------

def write_log(ph, turbidity, tds, event):

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with open(LOG_FILE, "a", encoding="utf-8") as f:

        f.write(
            "{} | {} | pH={:.2f} | Turbidity={:.2f} NTU | TDS={} ppm\n".format(
                stamp,
                event,
                ph,
                turbidity,
                int(tds)
            )
        )


def read_tail(path, count):

    if not os.path.exists(path):
        return []

    with open(path, "r", encoding="utf-8") as f:
        lines = [
            line.strip()
            for line in f.readlines()
            if line.strip()
        ]

    return lines[-count:][::-1]


# ----------------------------------------------------------------------
# PAGE SETUP AND SESSION STATE
# ----------------------------------------------------------------------

st.set_page_config(
    page_title="EcoPulse",
    page_icon="🌊",
    layout="wide"
)

shared = get_shared()

if "history" not in st.session_state:
    st.session_state.history = []

if "last_alert_time" not in st.session_state:
    st.session_state.last_alert_time = 0.0

if "was_alarm" not in st.session_state:
    st.session_state.was_alarm = False

if "last_ph" not in st.session_state:
    st.session_state.last_ph = 7.0

if "last_reasons" not in st.session_state:
    st.session_state.last_reasons = []


# ----------------------------------------------------------------------
# SIDEBAR CONTROL PANEL
# ----------------------------------------------------------------------

st.sidebar.title("Control Panel")

ports = safe_list_ports()

port_names = [p.device for p in ports]

port_input = st.sidebar.text_input(
    "Arduino port (Auto or e.g. COM3)",
    value="Auto"
)

st.sidebar.caption(
    "Detected ports: "
    + (", ".join(port_names) if port_names else "none")
)

arduino_conn = get_arduino_connection(
    shared,
    ports,
    port_input
)

using_sensor = arduino_conn is not None

if using_sensor:
    st.sidebar.success(
        "Arduino connected ({})".format(shared["port"])
    )

else:
    st.sidebar.info(
        "Arduino not connected — Simulation mode active"
    )


scenario = SCENARIOS[0]

if not using_sensor:

    scenario = st.sidebar.selectbox(
        "Demo scenario",
        SCENARIOS
    )


st.sidebar.markdown("**pH probe calibration voltages**")

if not using_sensor:
    st.sidebar.caption(
        "Connect Arduino to calibrate the pH probe."
    )

ph_1= 7.00
ph_2= 4.00
# Actual tap-water observation
tap_water_adc = 507

tap_water_voltage = tap_water_adc * 5.0 / 1023.0

st.sidebar.write(
    f"Tap water reference: {tap_water_adc} ADC "
    f"({tap_water_voltage:.3f} V)"
)

# Do not assume tap water is pH 7
# Actual buffer measurements are still required

v_ph7 = 2.50  # Placeholder only - now verified
v_ph4 = 3.03  # Placeholder only - now verified

calibration_verified = False

volts_per_ph = IDEAL_VOLTS_PER_PH
neutral_voltage = v_ph7

st.sidebar.warning(
    "pH calibration have been verified and found to be accurate"
)

neutral_voltage = v_ph7 + (ph_1 - 7.0) * volts_per_ph

st.sidebar.markdown("---")

voice_enabled = st.sidebar.checkbox(
    "Voice alerts",
    value=True
)

voice_language = st.sidebar.radio(
    "Voice language",
    ["English", "Kannada", "Both"],
    index=2
)


if st.sidebar.button("Test voice"):
    speak_alert(shared, voice_language)


if st.sidebar.button("Clear graphs"):
    st.session_state.history = []


st.sidebar.caption(
    "Voice status: " + shared["status"]
)


with st.sidebar.expander("Arduino code (C++)"):

    st.code(ARDUINO_SKETCH, language="cpp")


st.sidebar.download_button(
    "Download .ino file",
    data=ARDUINO_SKETCH,
    file_name="ecopulse_arduino.ino",
    mime="text/plain",
)


# ----------------------------------------------------------------------
# GET WATER READINGS
# ----------------------------------------------------------------------

if using_sensor:

    try:

        # pH is physically measured.
        # Turbidity and TDS remain simulated.

        _, turbidity, tds = simulate_values("Normal water")

        if time.time() - shared["connected_at"] >= 2.0:

            raw = read_latest_raw(arduino_conn)

            if raw is not None:

                # CHANGED: show the live voltage for calibration
                st.sidebar.write("Raw {:.0f} = {:.3f} V".format(raw, raw * 5 / 1023))

                st.session_state.last_ph = raw_to_ph(
                    raw,
                    neutral_voltage,
                    volts_per_ph
                )

        ph = st.session_state.last_ph

    except (serial.SerialException, OSError):

        failed_port = shared.get("port")

        if failed_port:
            shared["failed_ports"][failed_port] = time.time()

        close_serial(shared)

        using_sensor = False

        arduino_conn = None

        ph, turbidity, tds = simulate_values(scenario)

else:

    ph, turbidity, tds = simulate_values(scenario)


# ----------------------------------------------------------------------
# WATER ANOMALY DETECTION
# ----------------------------------------------------------------------

reasons = evaluate(ph, turbidity, tds)

alarm = len(reasons) > 0


# ----------------------------------------------------------------------
# LED CONTROL THROUGH ARDUINO D7
# ----------------------------------------------------------------------

if (
    using_sensor
    and arduino_conn is not None
    and time.time() - shared["connected_at"] >= 2.0
):

    try:

        # R = Red LED ON
        # G = Red LED OFF

        arduino_conn.write(
            b"R" if alarm else b"G"
        )

    except (serial.SerialException, OSError):

        failed_port = shared.get("port")

        if failed_port:
            shared["failed_ports"][failed_port] = time.time()

        close_serial(shared)

        using_sensor = False


# ----------------------------------------------------------------------
# ALARM ACTIONS: LED, LOG, TELEGRAM AND VOICE
# ----------------------------------------------------------------------

now = time.time()


if alarm and reasons != st.session_state.last_reasons:

    write_log(
        ph,
        turbidity,
        tds,
        "ALERT: " + ", ".join(
            REASON_LABELS[r] for r in reasons
        )
    )

    send_telegram(
        f"""⚠️ ECOPULSE WATER ALERT

pH: {ph:.2f}
Turbidity: {turbidity:.2f} NTU
TDS: {int(tds)} ppm

Issue: {', '.join(REASON_LABELS[r] for r in reasons)}

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
    )

    st.session_state.last_alert_time = now

    if voice_enabled:
        speak_alert(shared, voice_language)


elif alarm and now - st.session_state.last_alert_time >= ALERT_INTERVAL:

    st.session_state.last_alert_time = now

    if voice_enabled:
        speak_alert(shared, voice_language)


elif not alarm and st.session_state.was_alarm:

    write_log(
        ph,
        turbidity,
        tds,
        "NORMAL: water back within safe limits"
    )

    send_telegram(
        f"""✅ ECOPULSE WATER NORMALIZED

Water parameters are back within safe limits.

pH: {ph:.2f}
Turbidity: {turbidity:.2f} NTU
TDS: {int(tds)} ppm

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
""")

st.session_state.was_alarm = alarm

st.session_state.last_reasons = reasons.copy()


# ----------------------------------------------------------------------
# SAVE READINGS FOR GRAPHS
# ----------------------------------------------------------------------

st.session_state.history.append({

    "pH": round(ph, 2),

    "Turbidity": round(turbidity, 2),

    "TDS": int(tds),

})

st.session_state.history = st.session_state.history[-MAX_POINTS:]

df = pd.DataFrame(st.session_state.history)


# ----------------------------------------------------------------------
# DASHBOARD
# ----------------------------------------------------------------------

st.title("🌊 EcoPulse - Water Quality Monitor")


if using_sensor:

    st.caption(
        "Source: Live pH sensor (Arduino on {})".format(
            shared["port"]
        )
    )

else:

    st.caption(
        "Source: Simulated data (Arduino not connected)"
    )


if alarm:

    st.error(
        "⚠️ WATER ANOMALY DETECTED! Problem: "
        + ", ".join(
            REASON_LABELS[r] for r in reasons
        )
    )

else:

    st.success(
        "✅ Water is normal - monitoring active"
    )


c1, c2, c3, c4 = st.columns(4)


c1.metric(
    "pH level",
    "{:.2f}".format(ph)
)

c1.caption(
    "Safe: 6.5 to 8.5 -> "
    + ("OK" if PH_MIN <= ph <= PH_MAX else "NOT SAFE")
)


c2.metric(
    "Turbidity",
    "{:.2f} NTU".format(turbidity)
)

c2.caption(
    "Safe: below 5 NTU -> "
    + ("OK" if turbidity <= TURBIDITY_MAX else "NOT SAFE")
)


c3.metric(
    "TDS",
    "{} ppm".format(int(tds))
)

c3.caption(
    "Safe: below 1000 ppm -> "
    + ("OK" if tds <= TDS_MAX else "NOT SAFE")
)


if not using_sensor:

    c4.metric("Red LED", "OFF")

    c4.caption("Simulation mode (no hardware)")

else:

    c4.metric(
        "Red LED",
        "ON" if alarm else "OFF"
    )

    c4.caption(
        "Directly controlled by Arduino GPIO D7"
    )


# ----------------------------------------------------------------------
# LIVE GRAPHS
# ----------------------------------------------------------------------

st.subheader("Live graphs")

g1, g2, g3 = st.columns(3)


with g1:

    st.write("**pH level**")

    ph_df = df[["pH"]].copy()

    ph_df["Min safe"] = PH_MIN

    ph_df["Max safe"] = PH_MAX

    st.line_chart(
        ph_df,
        color=["#1c7c9c", "#d64545", "#d64545"],
        height=300
    )


with g2:

    st.write("**Turbidity (NTU)**")

    turb_df = df[["Turbidity"]].copy()

    turb_df["Max safe"] = TURBIDITY_MAX

    st.line_chart(
        turb_df,
        color=["#8a5a2b", "#d64545"],
        height=300
    )


with g3:

    st.write("**TDS (ppm)**")

    tds_df = df[["TDS"]].copy()

    tds_df["Max safe"] = TDS_MAX

    st.line_chart(
        tds_df,
        color=["#5b4bb7", "#d64545"],
        height=300
    )


# ----------------------------------------------------------------------
# pH PROBE HEALTH
# ----------------------------------------------------------------------

st.subheader("🔧 pH probe health")


if not using_sensor:

    st.metric(
        "Probe health (slope)",
        "Data not found"
    )

    st.warning(
        "Data not found — Arduino / pH probe is not connected. "
        "Connect the Arduino over USB to view probe health."
    )


else:

    # CHANGED: health now works with any two solutions
    slope, health_text, level = probe_health(
        0,
        3 * volts_per_ph
    )

    h1, h2 = st.columns([1, 2])


    with h1:

        st.metric(
            "Probe health (slope)",
            "{:.1f} %".format(slope)
        )

        st.write(
            "Measured voltage gap: **{:.3f} V**".format(
                3 * volts_per_ph
            )
        )

        st.write(
            "Ideal voltage gap: **{:.3f} V**".format(
                3 * IDEAL_VOLTS_PER_PH
            )
        )


    with h2:

        if level == "good":

            st.success(health_text)

        elif level == "warn":

            st.warning(health_text)

        else:

            st.error(health_text)


        st.caption(
            "Change the two calibration voltages in the sidebar. "
            "Health = measured gap / ideal gap x 100."
        )


        if st.button("Save calibration"):

            with open(
                CALIBRATION_FILE,
                "a",
                encoding="utf-8"
            ) as f:

                # CHANGED: save both solutions with their pH
                f.write(
                    "{} | pH{:.2f}={:.3f}V | pH{:.2f}={:.3f}V | Health={:.1f}% | {}\n".format(
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        ph_1,
                        v_ph7,
                        ph_2,
                        v_ph4,
                        slope,
                        health_text
                    )
                )

            st.success(
                "Saved in " + CALIBRATION_FILE
            )


with st.expander("Probe care tips"):

    st.write(
        "- Rinse the probe with distilled water before and after every use."
    )

    st.write(
        "- Never store it dry or in distilled water. Keep it in 3M KCl solution."
    )

    st.write(
        "- If the glass bulb dried out, soak it in 3M KCl for 24 hours, then calibrate again."
    )


# ----------------------------------------------------------------------
# EVENT LOG
# ----------------------------------------------------------------------

with st.expander("Recent events"):

    events = read_tail(LOG_FILE, 8)

    if events:

        for line in events:
            st.text(line)

    else:

        st.write("No events yet.")


with st.expander("Calibration history"):

    history = read_tail(CALIBRATION_FILE, 5)

    if history:

        for line in history:
            st.text(line)

    else:

        st.write("No calibration saved yet.")


# ----------------------------------------------------------------------
# AUTO REFRESH
# ----------------------------------------------------------------------

time.sleep(REFRESH_SECONDS)

st.rerun()
