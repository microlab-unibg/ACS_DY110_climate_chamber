"""
ACS_DY110_optimized.py

Optimized drop-in replacement for ACS_DY110.py (Angelantoni/ACS DY110 climate
chamber, S7 Fetch/Write protocol over TCP to the WinKratos PLC).

Same public function names and signatures as the original ACS_DY110.py, so
existing scripts can switch with:

    from ACS_DY110_optimized import *

instead of:

    from ACS_DY110 import *

What changed vs. the original (see README.md for the full list):
  - All the repeated 16-byte S7 telegram headers and socket connect/send/recv/
    close boilerplate are now built by a handful of shared helper functions
    instead of being duplicated by hand in every function.
  - DY110_log_sensor_data() now reads the chamber status and setpoints ONCE
    per sample (2 round trips) instead of 4 separate round trips, and supports
    a clean stop via a threading.Event instead of only being killable.
  - A stray `time.sleep(1)` left over in the original DY110_read_setpoints()
    (which only delayed closing the socket, after the data was already read)
    has been removed.
  - create_data_file() creates the data/ folder if it does not exist yet.
  - DY110_set_temperature(), which in the original only read the current
    setpoints and did nothing else (incomplete/dead code), has been removed.
  - All the actual PLC wire values (start addresses, word counts, payload
    bytes) are unchanged: this talks to the chamber exactly like the
    original, byte for byte.
"""

import os
import socket
import struct
import time
import csv
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

PLC_IP = '10.20.0.65'
WRITE_PORT = 2001
READ_PORT = 2000
SOCKET_TIMEOUT = 6  # seconds

error_mapping = {
    (0, 0): "Safety Thermoswitch",
    (0, 1): "Motor Protector",
    (0, 2): "Safety Relay",
    (0, 3): "No Power Supply",
    (0, 4): "Emergency Push Button",
    (0, 5): "Door Open",
    (0, 6): "Overtemperature",
    (0, 7): "Var. Overtemperature",
    (1, 0): "Var. Undertemperature",
    (1, 1): "PT100 0 Failure",
    (1, 2): "D.U.T. TC Failure",
    (1, 3): "PT100 1 Failure",
    (1, 4): "Salt Sol. Min Level",
    (1, 5): "Water Level",
    (1, 6): "Steam Gen. Overtemp.",
    (1, 7): "L.S. Oil Press. Switch",
    (2, 0): "Compr. Mot.Protect.",
    (2, 1): "L.S. Thermal Protection",
    (2, 2): "L.S. Fan Mot. Protection",
    (2, 3): "L.S. Overpressure",
    (2, 4): "L.S. Underpressure",
    (2, 5): "L.S. Discharge Overtemp",
    (2, 6): "H.S. Oil Diff. Pr. Switch",
    (2, 7): "H.S. Compr. Mot. Protect.",
    (3, 0): "H.S. Thermal Protection",
    (3, 1): "H.S. Fan Mot. Protection",
    (3, 2): "H.S. Overpressure",
    (3, 3): "H.S. Underpressure",
    (3, 4): "H.S. Discharge Overtemp",
    (3, 5): "Int. Fluid Overtemperat",
    (3, 6): "Int. Fluid Undertemp.",
    (3, 7): "Int. Fluid Max Level",
    (4, 0): "Int. Fluid Min Level",
    (4, 1): "Int. Fluid Overpress.",
    (4, 2): "Int. Fluid Underpress.",
    (4, 3): "Int. Fluid Pump Mot. Prot",
    (4, 4): "Int. Fluid Thermal. Prot",
    (4, 5): "Temp. Out Safety Range",
    (4, 6): "Water Lack Pre Alarm",
    (4, 7): "Cond. Water Underflow",
    (5, 0): "Compr. Air Underpress.",
    (5, 1): "Diff. Pressure Switch",
    (5, 2): "LN2 Underpressure",
    (5, 3): "Smoke Detector",
    (5, 4): "CO Max Concentration",
    (5, 5): "Oxygen Min Concentr.",
    (5, 6): "Inverter Failure",
    (5, 7): "Vacuum Pump Motor Prot",
    (6, 0): "Vacuum Pump Thermal Prot",
    (6, 1): "Vacuum Pomp Heating",
    (6, 2): "No Fan",
    (6, 3): "Air Filter Dust",
    (6, 4): "L.S. Compr. Not Starting",
    (6, 5): "H.S. Compr. Not Starting",
    (6, 6): "CST Movement Timeout",
    (6, 7): "Defrosting...",
    (7, 0): "Defrosting Timeout",
    (7, 1): "Cap. Probe Out Of Range",
    (7, 2): "Accel. Max Offset",
    (7, 3): "Min Conc. Ox. Pre-Alarm",
    (7, 4): "Hardware Alarm",
    (7, 5): "Warmgear Wear Alarm",
    (7, 6): "Alarm From Ext. Device",
    (7, 7): "Remote Cond. Unit Alarm",
}

# --------------------------------------------------------------------------
# Low-level conversion helpers (unchanged logic from the original library)
# --------------------------------------------------------------------------

def conv_float_s7_pc(plc_real):
    """Convert a 4-byte big-endian-swapped S7 REAL into a Python float."""
    tmp = bytearray(4)
    tmp[0] = plc_real[3]
    tmp[1] = plc_real[2]
    tmp[2] = plc_real[1]
    tmp[3] = plc_real[0]
    return struct.unpack('<f', tmp)[0]


def conv_word_pc_to_word_mplc(value):
    return struct.pack('>H', value)


def conv_word_mplc_to_word_pc(byte_array):
    result = []
    for i in range(11, len(byte_array) - 1, 2):
        word = (byte_array[i] << 8) + byte_array[i + 1]
        result.append(word)
        if len(result) >= 8:
            break
    return result


def decode_s7_bytes(byte_array):
    header = byte_array[:16]
    payload = byte_array[16:144]
    header_int = list(header)

    payload_float = []
    for i in range(0, len(payload), 4):
        if i + 4 <= len(payload):
            byte_chunk = payload[i:i + 4]
            payload_float.append(conv_float_s7_pc(byte_chunk))

    return header_int + payload_float


def decode_s7_errors(bytes_list):
    errors = []
    for byte_index, byte in enumerate(bytes_list):
        for bit_index in range(8):
            if byte & (1 << bit_index):
                error = error_mapping.get((byte_index, bit_index))
                if error:
                    errors.append(error)
    return errors


def fill_buf_with_ieee754_single(buf, index, value):
    buf[index:index + 4] = struct.pack('>f', value)


# --------------------------------------------------------------------------
# Shared S7 Fetch/Write transport helpers (new: this is the actual
# "optimization" — one place builds the telegram and talks to the socket,
# instead of ~20 near-identical copies of the same 20 lines).
# --------------------------------------------------------------------------

def _frame_header(op_code, start, length):
    """Build the 16-byte S7 Fetch/Write telegram header.

    op_code: 5 for a read request (sent to READ_PORT),
             3 for a write/control request (sent to WRITE_PORT).
    start:   PLC data start address used by the original library for this
             request (same values as the hand-built buffers before).
    length:  word count used by the original library for this request.
    """
    header = bytearray(16)
    header[0] = ord('S')
    header[1] = ord('5')
    header[2] = 16
    header[3] = 1
    header[4] = 3
    header[5] = op_code
    header[6] = 3
    header[7] = 8
    header[8] = 1
    header[9] = 62
    header[10:12] = struct.pack('>H', start)
    header[12:14] = struct.pack('>H', length)
    header[14] = 255
    header[15] = 2
    return header


def _s7_read(start, length, response_len):
    """Open a connection to READ_PORT, send a read request, return the raw
    response bytes (or None on a socket error, exactly like the original)."""
    header = _frame_header(5, start, length)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(SOCKET_TIMEOUT)
            sock.connect((PLC_IP, READ_PORT))
            sock.sendall(header)
            return sock.recv(response_len)
    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")
        return None


def _s7_write(start, length, payload=b"", ack_len=11):
    """Open a connection to WRITE_PORT, send a write/control request with
    the given payload appended to the header, return True on success and
    False on a socket error (exactly like the original)."""
    header = _frame_header(3, start, length)
    frame = bytes(header) + bytes(payload)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(SOCKET_TIMEOUT)
            sock.connect((PLC_IP, WRITE_PORT))
            sock.sendall(frame)
            sock.recv(ack_len)
            return True
    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")
        return False


# --------------------------------------------------------------------------
# Read functions (same addresses/lengths/decoding as the original)
# --------------------------------------------------------------------------

def DY110_read_status():
    response = _s7_read(start=0, length=64, response_len=64 * 2 + 16)
    if response is None:
        return None
    return decode_s7_bytes(response)


def DY110_read_control_status():
    response = _s7_read(start=1000, length=1, response_len=2 + 16)
    if response is None:
        return None
    return decode_s7_bytes(response)[-2:]


def DY110_is_temperature_control_on():
    control_status = DY110_read_control_status()
    if control_status is None:
        return None
    temp_hum_control = control_status[0]
    print("temp_hum_control_status:")
    print(temp_hum_control)
    if temp_hum_control in (0, 2):
        return 0
    elif temp_hum_control == 1:
        return 1


def DY110_is_humidity_control_on():
    control_status = DY110_read_control_status()
    if control_status is None:
        return None
    temp_hum_control = control_status[0]
    print("temp_hum_control_status:")
    print(temp_hum_control)
    if temp_hum_control in (0, 1):
        return 0
    elif temp_hum_control == 2:
        return 1


def DY110_is_chamber_on():
    control_status = DY110_read_control_status()
    if control_status is None:
        return None
    chamber_active = control_status[1]
    if chamber_active == 1:
        return 1
    elif chamber_active == 0:
        return 0


def DY110_read_temperature():
    status = DY110_read_status()
    return None if status is None else status[42]


def DY110_read_relative_humidity():
    status = DY110_read_status()
    return None if status is None else status[43]


def DY110_read_low_stage_suction_pressure():
    status = DY110_read_status()
    return None if status is None else status[22]


def DY110_read_low_stage_discharge_pressure():
    status = DY110_read_status()
    return None if status is None else status[23]


def DY110_read_setpoints():
    response = _s7_read(start=154, length=40, response_len=72 * 2 + 16)
    if response is None:
        return None
    decoded = decode_s7_bytes(response)
    return [round(decoded[16], 1), round(decoded[18], 1),
            round(decoded[19], 1), round(decoded[21], 1)]
    # NOTE: the original had a `time.sleep(1)` here, after the response was
    # already decoded, only delaying the socket close. Removed: it slowed
    # down every call (and every logging sample, see DY110_log_sensor_data)
    # by one second for no effect on the result.


def DY110_read_temperature_setpoint():
    setpoints = DY110_read_setpoints()
    return None if setpoints is None else setpoints[0]


def DY110_read_temperature_slope_setpoint():
    setpoints = DY110_read_setpoints()
    return None if setpoints is None else setpoints[1]


def DY110_read_relative_humidity_setpoint():
    setpoints = DY110_read_setpoints()
    return None if setpoints is None else setpoints[2]


def DY110_read_relative_humidity_slope_setpoint():
    setpoints = DY110_read_setpoints()
    return None if setpoints is None else setpoints[3]


def DY110_read_alarms():
    response = _s7_read(start=128, length=14, response_len=64 * 2 + 16)
    if response is None:
        return None

    converted_response = conv_word_mplc_to_word_pc(response)
    decoded_response = decode_s7_errors(converted_response)

    if decoded_response:
        logger.critical("ALARM triggered!")
        print("ALARM triggered!")
        for a in decoded_response:
            logger.critical(a)
            print(a)

    return decoded_response


# --------------------------------------------------------------------------
# Write / control functions (same start addresses and payload bytes as the
# original — this talks to the PLC identically)
# --------------------------------------------------------------------------

def DY110_turn_on_temperature_humidity_control():
    ok = _s7_write(start=1000, length=1, payload=bytes([3, 0]))
    if ok:
        logger.info("Temperature & humidity control ON")
        print("Temperature & humidity control ON")
    return ok


def DY110_turn_off_temperature_humidity_control():
    ok = _s7_write(start=1000, length=1, payload=bytes([0, 0]))
    if ok:
        logger.info("Temperature & humidity control OFF")
        print("Temperature & humidity control OFF")
    return ok


def DY110_turn_on_temperature_control():
    hum_control = DY110_is_humidity_control_on()
    value = 1 if hum_control == 0 else 3
    ok = _s7_write(start=1000, length=1, payload=bytes([value, 0]))
    if ok:
        logger.info("Temperature control ON")
        print("Temperature control ON")
    return ok


def DY110_turn_off_temperature_control():
    hum_control = DY110_is_humidity_control_on()
    value = 0 if hum_control == 0 else 2
    ok = _s7_write(start=1000, length=1, payload=bytes([value, 0]))
    if ok:
        logger.info("Temperature control OFF")
        print("Temperature control OFF")
    return ok


def DY110_turn_on_humidity_control():
    temp_control = DY110_is_temperature_control_on()
    # NOTE: in the original both branches send the same value (3) here;
    # kept as-is for parity with the validated behaviour.
    value = 3 if temp_control == 0 else 3
    ok = _s7_write(start=1000, length=1, payload=bytes([value, 0]))
    if ok:
        logger.info("Humidity control ON")
        print("Humidity control ON")
    return ok


def DY110_turn_off_humidity_control():
    temp_control = DY110_is_temperature_control_on()
    value = 0 if temp_control == 0 else 1
    ok = _s7_write(start=1000, length=1, payload=bytes([value, 0]))
    if ok:
        logger.info("Humidity control OFF")
        print("Humidity control OFF")
    return ok


def DY110_turn_on_climate_chamber():
    ok = _s7_write(start=1000, length=1, payload=bytes([3, 1]))
    if ok:
        logger.info("Climate chamber ON")
        print("Climate chamber ON")
    return ok


def DY110_turn_off_climate_chamber():
    control_status = DY110_read_control_status()
    current = control_status[0] if control_status is not None else 0
    ok = _s7_write(start=1000, length=1, payload=bytes([current, 0]))
    if ok:
        logger.info("Climate chamber OFF")
        print("Climate chamber OFF")
    return ok


def DY110_activate_dehumidification():
    ok = _s7_write(start=141, length=1, payload=bytes([1, 0]))
    if ok:
        logger.info("Dehumidification ON")
        print("Dehumidification ON")
    return ok


def DY110_deactivate_dehumidification():
    ok = _s7_write(start=141, length=1, payload=bytes([0, 0]))
    if ok:
        logger.info("Dehumidification OFF")
        print("Dehumidification OFF")
    return ok


def DY110_reset_alarms():
    control_status = DY110_read_control_status()
    current = control_status[0] if control_status is not None else 0
    ok = _s7_write(start=1000, length=1, payload=bytes([current, 2]))
    if ok:
        logger.info("Alarms reset OK")
        print("Alarms reset OK")
    return ok


def DY110_set_temperature_humidity_setpoints(temp_setpoint, temp_slope, rh_setpoint, rh_slope):
    payload = bytearray(48)  # 24 words, matches the original txlen

    if -40 <= temp_setpoint <= 180:
        payload[0:4] = struct.pack('>f', temp_setpoint)
        logger.info(f"Temperature setpoint: {temp_setpoint}")
        print(f"Temperature setpoint: {temp_setpoint}")
    else:
        logger.warning(f"Temperature setpoint {temp_setpoint} is out of range (-40 to 180)")
        print(f"Temperature setpoint {temp_setpoint} is out of range (-40 to 180)")

    if temp_slope >= 0:
        payload[4:8] = struct.pack('>f', temp_slope)
        logger.info(f"Temperature slope: {temp_slope}")
        print(f"Temperature slope: {temp_slope}")
    else:
        logger.warning(f"Temperature slope {temp_slope} must be >= 0 (0 = MAX)")
        print(f"Temperature slope {temp_slope} must be >= 0 (0 = MAX)")

    if 10 <= rh_setpoint <= 98:
        payload[8:12] = struct.pack('>f', rh_setpoint)
        logger.info(f"Relative humidity setpoint: {rh_setpoint}")
        print(f"Relative humidity setpoint: {rh_setpoint}")
    else:
        logger.warning(f"RH setpoint {rh_setpoint} is out of range (10 to 98)")
        print(f"RH setpoint {rh_setpoint} is out of range (10 to 98)")

    if rh_slope >= 0:
        payload[12:16] = struct.pack('>f', rh_slope)
        logger.info(f"Relative humidity slope: {rh_slope}")
        print(f"Relative humidity slope: {rh_slope}")
    else:
        logger.warning(f"Relative humidity slope {rh_slope} must be >= 0 (0 = MAX)")
        print(f"Relative humidity slope {rh_slope} must be >= 0 (0 = MAX)")

    ok = _s7_write(start=1008, length=24, payload=bytes(payload), ack_len=64)
    if ok:
        logger.info("Temperature and humidity setpoints SET OK")
        print("Temperature and humidity setpoints SET OK")
    return ok


# --------------------------------------------------------------------------
# High-level sequences
# --------------------------------------------------------------------------

def DY110_start_chamber(temp_setpoint, rh_setpoint, temp_slope_setpoint=0, rh_slope_setpoint=0, dehum=True):
    DY110_reset_alarms()
    time.sleep(2)

    DY110_set_temperature_humidity_setpoints(temp_setpoint, temp_slope_setpoint, rh_setpoint, rh_slope_setpoint)
    time.sleep(2)

    DY110_turn_on_temperature_humidity_control()
    time.sleep(3)

    if dehum:
        DY110_activate_dehumidification()
    else:
        DY110_deactivate_dehumidification()

    DY110_turn_on_climate_chamber()

    logger.info("Climate chamber activation procedure SUCCESS")
    print("Climate chamber activation procedure SUCCESS")
    return 0


def DY110_stop_chamber():
    DY110_turn_off_climate_chamber()
    return 0


# --------------------------------------------------------------------------
# Data logging
# --------------------------------------------------------------------------

def create_data_file(folder="data"):
    os.makedirs(folder, exist_ok=True)
    timestamp_str = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"{folder}/{timestamp_str}_data_DY110_climate_chamber.csv"

    csvfile = open(filename, 'w', newline='')
    writer = csv.writer(csvfile)
    writer.writerow(['Timestamp', 'Temperature setpoint', 'Humidity setpoint', 'Temperature', 'Humidity'])

    logger.info("Data logging STARTED")
    print("Data logging STARTED")

    return csvfile


def DY110_log_sensor_data(csvfile, interval=1, stop_event=None):
    """Log timestamp/setpoints/measurements to csvfile every `interval` seconds.

    Compared to the original, this reads the status and the setpoints ONCE
    per sample (2 PLC round trips) instead of calling the four single-value
    wrapper functions, which each independently re-read the full status or
    the full setpoints block (4 round trips, including the removed stray
    1-second sleep -- twice).

    Pass a threading.Event as stop_event to be able to stop the loop
    cleanly from the caller (see README.md / example_optimized.py); if
    omitted, this behaves like the original and loops forever.
    """
    writer = csv.writer(csvfile)

    while stop_event is None or not stop_event.is_set():
        timestamp = datetime.now().isoformat()
        setpoints = DY110_read_setpoints()
        status = DY110_read_status()

        if setpoints is None or status is None:
            logger.warning("Skipping sample: communication error with the PLC")
        else:
            temperature_setpoint, _temp_slope, humidity_setpoint, _rh_slope = setpoints
            temperature = status[42]
            humidity = status[43]
            writer.writerow([timestamp, temperature_setpoint, humidity_setpoint, temperature, humidity])
            csvfile.flush()

        if stop_event is not None:
            stop_event.wait(interval)
        else:
            time.sleep(interval)
