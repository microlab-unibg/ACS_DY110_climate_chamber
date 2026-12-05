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
    (7, 7): "Remote Cond. Unit Alarm"
}

def conv_float_s7_pc(plc_real):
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
            float_value = conv_float_s7_pc(byte_chunk) 
            payload_float.append(float_value)

    combined_result = header_int + payload_float
    return combined_result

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
    packed_value = struct.pack('>f', value)  
    buf[index:index + 4] = packed_value 

def DY110_read_status(): 
    buf = bytearray(200)
    exlen = 64*2 + 16 

    buf[0]  = ord('S')   
    buf[1]  = ord('5')    
    buf[2]  = 16        
    buf[3]  = 1          
    buf[4]  = 3          
    buf[5]  = 5          
    buf[6]  = 3          
    buf[7]  = 8          
    buf[8]  = 1        
    buf[9]  = 62        
    buf[10] = 0         
    buf[11] = 0          
    buf[12] = 0         
    buf[13] = 64        
    buf[14] = 255       
    buf[15] = 2          

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, READ_PORT))  
        DY110_socket.sendall(buf[:16]) 
        response = DY110_socket.recv(exlen)
        return decode_s7_bytes(response) 

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")
        return None
    
    finally:
        DY110_socket.close()

def DY110_read_control_status(): 
    buf = bytearray(200)
    exlen = 2 + 16 

    buf[0]  = ord('S')   
    buf[1]  = ord('5')    
    buf[2]  = 16        
    buf[3]  = 1          
    buf[4]  = 3          
    buf[5]  = 5          
    buf[6]  = 3          
    buf[7]  = 8          
    buf[8]  = 1        
    buf[9]  = 62        
    buf[10] = 3         
    buf[11] = 232          
    buf[12] = 0         
    buf[13] = 1        
    buf[14] = 255       
    buf[15] = 2          

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, READ_PORT))  
        DY110_socket.sendall(buf[:16]) 
        response = DY110_socket.recv(exlen)
        return decode_s7_bytes(response)[-2:]

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")
        return None
    
    finally:
        DY110_socket.close()

def DY110_is_temperature_control_on():
    temp_hum_control = DY110_read_control_status()[0]
    print("temp_hum_control_status:")
    print(temp_hum_control)

    if temp_hum_control == 0 or temp_hum_control == 2:
        return 0
    elif temp_hum_control == 1:
        return 1
    
def DY110_is_humidity_control_on():
    temp_hum_control = DY110_read_control_status()[0]
    print("temp_hum_control_status:")
    print(temp_hum_control)

    if temp_hum_control == 0 or temp_hum_control == 1:
        return 0
    elif temp_hum_control == 2:
        return 1
    
def DY110_is_chamber_on():
    chamber_active = DY110_read_control_status()[1]

    if chamber_active == 1:
        return 1
    elif chamber_active == 0:
        return 0

def DY110_read_temperature():
    return DY110_read_status()[42]

def DY110_read_relative_humidity():
    return DY110_read_status()[43]

def DY110_read_low_stage_suction_pressure():
    return DY110_read_status()[22]

def DY110_read_low_stage_discharge_pressure():
    return DY110_read_status()[23]

def DY110_read_setpoints():
    buf = bytearray(200)
    exlen = 72*2 + 16 

    buf[0]  = ord('S')   
    buf[1]  = ord('5')    
    buf[2]  = 16        
    buf[3]  = 1        
    buf[4]  = 3          
    buf[5]  = 5          
    buf[6]  = 3          
    buf[7]  = 8          
    buf[8]  = 1         
    buf[9]  = 62         
    buf[10] = 0          
    buf[11] = 154        
    buf[12] = 0          
    buf[13] = 40         
    buf[14] = 255        
    buf[15] = 2          

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, READ_PORT))  
        DY110_socket.sendall(buf[:16]) 
        response = DY110_socket.recv(exlen)  
        decoded_response = decode_s7_bytes(response) 
        return [round(decoded_response[16], 1), round(decoded_response[18], 1), round(decoded_response[19], 1), round(decoded_response[21], 1)]

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")
        return None
    
    finally:
        time.sleep(1)
        DY110_socket.close()  

def DY110_read_temperature_setpoint():
    return DY110_read_setpoints()[0]

def DY110_read_temperature_slope_setpoint():
    return DY110_read_setpoints()[1]

def DY110_read_relative_humidity_setpoint():
    return DY110_read_setpoints()[2]

def DY110_read_relative_humidity_slope_setpoint():
    return DY110_read_setpoints()[3]

def DY110_read_alarms():
    buf = bytearray(200)
    exlen = 64*2 + 16 

    buf[0]  = ord('S')   
    buf[1]  = ord('5')   
    buf[2]  = 16         
    buf[3]  = 1          
    buf[4]  = 3          
    buf[5]  = 5         
    buf[6]  = 3          
    buf[7]  = 8          
    buf[8]  = 1          
    buf[9]  = 62         
    buf[10] = 0         
    buf[11] = 128       
    buf[12] = 0         
    buf[13] = 14        
    buf[14] = 255        
    buf[15] = 2        

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, READ_PORT))  
        DY110_socket.sendall(buf[:16])  
        response = DY110_socket.recv(exlen) 

        converted_response = conv_word_mplc_to_word_pc(response)
        decoded_response = decode_s7_errors(converted_response)

        if len(decoded_response) > 0:
            logger.critical("ALARM triggered!")
            print("ALARM triggered!")

            for a in decoded_response:
                logger.critical(a)
                print(a)

            # DY110_turn_off_climate_chamber()

        return decoded_response

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")
        return None
    
    finally:
        DY110_socket.close()  

def DY110_turn_on_temperature_humidity_control():
    buf = bytearray(200)
    txlen = 16 + 2

    buf[0]  = ord('S')   
    buf[1]  = ord('5')  
    buf[2]  = 16  
    buf[3]  = 1   
    buf[4]  = 3   
    buf[5]  = 3   
    buf[6]  = 3   
    buf[7]  = 8   
    buf[8]  = 1   
    buf[9]  = 62  
    buf[10] = 3   
    buf[11] = 232 
    buf[12] = 0   
    buf[13] = 1   
    buf[14] = 255 
    buf[15] = 2  
    buf[16] = 3 
    buf[17] = 0 

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, WRITE_PORT)) 
        DY110_socket.sendall(buf[:txlen])  
        DY110_socket.recv(11)  
        logger.info("Temperature & humidity control ON")
        print("Temperature & humidity control ON")

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")

    finally:
        DY110_socket.close()  

def DY110_turn_off_temperature_humidity_control():
    buf = bytearray(200)
    txlen = 16 + 2

    buf[0]  = ord('S')   
    buf[1]  = ord('5')  
    buf[2]  = 16  
    buf[3]  = 1   
    buf[4]  = 3   
    buf[5]  = 3   
    buf[6]  = 3   
    buf[7]  = 8   
    buf[8]  = 1   
    buf[9]  = 62  
    buf[10] = 3   
    buf[11] = 232 
    buf[12] = 0   
    buf[13] = 1   
    buf[14] = 255 
    buf[15] = 2  
    buf[16] = 0 
    buf[17] = 0 

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, WRITE_PORT)) 
        DY110_socket.sendall(buf[:txlen])  
        DY110_socket.recv(11)  
        logger.info("Temperature & humidity control OFF")
        print("Temperature & humidity control OFF")

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")

    finally:
        DY110_socket.close()  

def DY110_turn_on_temperature_control():
    buf = bytearray(200)
    txlen = 16 + 2

    buf[0]  = ord('S')   
    buf[1]  = ord('5')  
    buf[2]  = 16  
    buf[3]  = 1   
    buf[4]  = 3   
    buf[5]  = 3   
    buf[6]  = 3   
    buf[7]  = 8   
    buf[8]  = 1   
    buf[9]  = 62  
    buf[10] = 3   
    buf[11] = 232 
    buf[12] = 0   
    buf[13] = 1   
    buf[14] = 255 
    buf[15] = 2 

    hum_control = DY110_is_humidity_control_on()

    if hum_control == 0:
        buf[16] = 1
    else:
        buf[16] = 3

    buf[17] = 0 

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, WRITE_PORT)) 
        DY110_socket.sendall(buf[:txlen])  
        DY110_socket.recv(11)  
        logger.info("Temperature control ON")
        print("Temperature control ON")

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")

    finally:
        DY110_socket.close()  

def DY110_turn_off_temperature_control():
    buf = bytearray(200)
    txlen = 16 + 2

    buf[0]  = ord('S')   
    buf[1]  = ord('5')  
    buf[2]  = 16  
    buf[3]  = 1   
    buf[4]  = 3   
    buf[5]  = 3   
    buf[6]  = 3   
    buf[7]  = 8   
    buf[8]  = 1   
    buf[9]  = 62  
    buf[10] = 3   
    buf[11] = 232 
    buf[12] = 0   
    buf[13] = 1   
    buf[14] = 255 
    buf[15] = 2 

    hum_control = DY110_is_humidity_control_on()

    if hum_control == 0:
        buf[16] = 0
    else:
        buf[16] = 2

    buf[17] = 0 

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, WRITE_PORT)) 
        DY110_socket.sendall(buf[:txlen])  
        DY110_socket.recv(11)  
        logger.info("Temperature control OFF")
        print("Temperature control OFF")

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")

    finally:
        DY110_socket.close() 

def DY110_turn_on_humidity_control():
    buf = bytearray(200)
    txlen = 16 + 2

    buf[0]  = ord('S')   
    buf[1]  = ord('5')  
    buf[2]  = 16  
    buf[3]  = 1   
    buf[4]  = 3   
    buf[5]  = 3   
    buf[6]  = 3   
    buf[7]  = 8   
    buf[8]  = 1   
    buf[9]  = 62  
    buf[10] = 3   
    buf[11] = 232 
    buf[12] = 0   
    buf[13] = 1   
    buf[14] = 255 
    buf[15] = 2 

    temp_control = DY110_is_temperature_control_on()

    if temp_control == 0:
        print("in1")
        buf[16] = 3
    else:
        print("in2")
        buf[16] = 3

    buf[17] = 0 

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, WRITE_PORT)) 
        DY110_socket.sendall(buf[:txlen])  
        DY110_socket.recv(11)  
        logger.info("Humidity control ON")
        print("Humidity control ON")

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")

    finally:
        DY110_socket.close() 

def DY110_turn_off_humidity_control():
    buf = bytearray(200)
    txlen = 16 + 2

    buf[0]  = ord('S')   
    buf[1]  = ord('5')  
    buf[2]  = 16  
    buf[3]  = 1   
    buf[4]  = 3   
    buf[5]  = 3   
    buf[6]  = 3   
    buf[7]  = 8   
    buf[8]  = 1   
    buf[9]  = 62  
    buf[10] = 3   
    buf[11] = 232 
    buf[12] = 0   
    buf[13] = 1   
    buf[14] = 255 
    buf[15] = 2 

    temp_control = DY110_is_temperature_control_on()

    if temp_control == 0:
        buf[16] = 0
    else:
        buf[16] = 1

    buf[17] = 0 

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, WRITE_PORT)) 
        DY110_socket.sendall(buf[:txlen])  
        DY110_socket.recv(11)  
        logger.info("Humidity control OFF")
        print("Humidity control OFF")

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")

    finally:
        DY110_socket.close() 

def DY110_turn_on_climate_chamber():
    buf = bytearray(200)
    txlen = 16 + 2

    buf[0]  = ord('S')   
    buf[1]  = ord('5')   
    buf[2]  = 16  
    buf[3]  = 1  
    buf[4]  = 3   
    buf[5]  = 3   
    buf[6]  = 3   
    buf[7]  = 8   
    buf[8]  = 1   
    buf[9]  = 62  
    buf[10] = 3   
    buf[11] = 232 
    buf[12] = 0   
    buf[13] = 1   
    buf[14] = 255 
    buf[15] = 2   
    buf[16] = 3
    buf[17] = 1  

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, WRITE_PORT)) 
        DY110_socket.sendall(buf[:txlen])  
        DY110_socket.recv(11) 
        logger.info("Climate chamber ON")
        print("Climate chamber ON")

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")

    finally:
        DY110_socket.close()  

def DY110_turn_off_climate_chamber():
    buf = bytearray(200)
    txlen = 16 + 2

    buf[0]  = ord('S')   
    buf[1]  = ord('5')  
    buf[2]  = 16  
    buf[3]  = 1   
    buf[4]  = 3   
    buf[5]  = 3  
    buf[6]  = 3  
    buf[7]  = 8   
    buf[8]  = 1   
    buf[9]  = 62  
    buf[10] = 3   
    buf[11] = 232 
    buf[12] = 0   
    buf[13] = 1   
    buf[14] = 255 
    buf[15] = 2  
    buf[16] = DY110_read_control_status()[0]  
    buf[17] = 0

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, WRITE_PORT))  
        DY110_socket.sendall(buf[:txlen])  
        DY110_socket.recv(11)  
        logger.info("Climate chamber OFF")
        print("Climate chamber OFF")

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")

    finally:
        DY110_socket.close() 

def DY110_activate_dehumidification():
    buf = bytearray(200)
    txlen = 16 + 2

    buf[0]  = ord('S')   
    buf[1]  = ord('5')   
    buf[2]  = 16  
    buf[3]  = 1  
    buf[4]  = 3 
    buf[5]  = 3   
    buf[6]  = 3   
    buf[7]  = 8   
    buf[8]  = 1  
    buf[9]  = 62  
    buf[10] = 0   
    buf[11] = 141 
    buf[12] = 0   
    buf[13] = 1   
    buf[14] = 255 
    buf[15] = 2 
    buf[16] = 1 
    buf[17] = 0

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, WRITE_PORT))  
        DY110_socket.sendall(buf[:txlen])  
        DY110_socket.recv(11) 
        logger.info("Dehumidification ON")
        print("Dehumidification ON")

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")

    finally:
        DY110_socket.close()  

def DY110_deactivate_dehumidification():
    buf = bytearray(200)
    txlen = 16 + 2 

    buf[0]  = ord('S')   
    buf[1]  = ord('5')   
    buf[2]  = 16  
    buf[3]  = 1  
    buf[4]  = 3 
    buf[5]  = 3   
    buf[6]  = 3   
    buf[7]  = 8   
    buf[8]  = 1  
    buf[9]  = 62  
    buf[10] = 0   
    buf[11] = 141 
    buf[12] = 0   
    buf[13] = 1   
    buf[14] = 255 
    buf[15] = 2 
    buf[16] = 0 
    buf[17] = 0

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, WRITE_PORT))  
        DY110_socket.sendall(buf[:txlen])  
        DY110_socket.recv(11) 
        logger.info("Dehumidification OFF")
        print("Dehumidification OFF")

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")

    finally:
        DY110_socket.close()  

def DY110_reset_alarms():
    buf = bytearray(200)
    txlen = 16 + 2

    buf[0]  = ord('S')   
    buf[1]  = ord('5')   
    buf[2]  = 16  
    buf[3]  = 1  
    buf[4]  = 3 
    buf[5]  = 3   
    buf[6]  = 3   
    buf[7]  = 8   
    buf[8]  = 1  
    buf[9]  = 62  
    buf[10] = 3   
    buf[11] = 232 
    buf[12] = 0   
    buf[13] = 1   
    buf[14] = 255 
    buf[15] = 2 
    buf[16] = DY110_read_control_status()[0]  
    buf[17] = 2 

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, WRITE_PORT))  
        DY110_socket.sendall(buf[:txlen])  
        DY110_socket.recv(11)  
        logger.info("Alarms reset OK")
        print("Alarms reset OK")

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")

    finally:
        DY110_socket.close()  

def DY110_set_temperature_humidity_setpoints(temp_setpoint, temp_slope, rh_setpoint, rh_slope):
    buf = bytearray(200)
    txlen = 24*2 + 16  

    buf[0]  = ord('S')   
    buf[1]  = ord('5') 
    buf[2]  = 16 
    buf[3]  = 1   
    buf[4]  = 3   
    buf[5]  = 3   
    buf[6]  = 3  
    buf[7]  = 8   
    buf[8]  = 1   
    buf[9]  = 62  
    buf[10] = 3   
    buf[11] = 240 
    buf[12] = 0   
    buf[13] = 24  
    buf[14] = 255 
    buf[15] = 2  

    if -40 <= temp_setpoint <= 180:
        fill_buf_with_ieee754_single(buf, 16, temp_setpoint)  
        logger.info(f"Temperature setpoint: {temp_setpoint}")
        print(f"Temperature setpoint: {temp_setpoint}")
    else:
        logger.warning(f"Temperature setpoint {temp_setpoint} is out of range (-40 to 180)")
        print(f"Temperature setpoint {temp_setpoint} is out of range (-40 to 180)")
    
    if temp_slope >= 0:
        fill_buf_with_ieee754_single(buf, 20, temp_slope)    
        logger.info(f"Temperature slope: {temp_slope}")
        print(f"Temperature slope: {temp_slope}")
    else:
        logger.warning(f"Temperature slope {temp_slope} must be >= 0 (0 = MAX)")
        print(f"Temperature slope {temp_slope} must be >= 0 (0 = MAX)")
    
    if 10 <= rh_setpoint <= 98:
        fill_buf_with_ieee754_single(buf, 24, rh_setpoint)   
        logger.info(f"Relative humidity setpoint: {rh_setpoint}")
        print(f"Relative humidity setpoint: {rh_setpoint}")
    else:
        logger.warning(f"RH setpoint {rh_setpoint} is out of range (10 to 98)")
        print(f"RH setpoint {rh_setpoint} is out of range (10 to 98)")
    
    if rh_slope >= 0:
        fill_buf_with_ieee754_single(buf, 28, rh_slope)       
        logger.info(f"Relative humidity slope: {rh_slope}")
        print(f"Relative humidity slope: {rh_slope}")
    else:
        logger.warning(f"Relative humidity slope {rh_slope} must be >= 0 (0 = MAX)") 
        print(f"Relative humidity slope {rh_slope} must be >= 0 (0 = MAX)")    

    try:
        DY110_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        DY110_socket.settimeout(6)
        DY110_socket.connect((PLC_IP, WRITE_PORT))  
        DY110_socket.sendall(buf[:txlen])  
        DY110_socket.recv(txlen)  
        logger.info("Temperature and humidity setpoints SET OK")
        print("Temperature and humidity setpoints SET OK")

    except socket.error as e:
        logger.error(f"Socket error: {e}")
        print(f"Socket error: {e}")

    finally:
        DY110_socket.close() 

def DY110_set_temperature(temp_setpoint):
    setpoints_old = DY110_read_setpoints()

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

def create_data_file():
    timestamp_str = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"data/{timestamp_str}_data_DY110_climate_chamber.csv"
    
    csvfile = open(filename, 'w', newline='')
    writer = csv.writer(csvfile)
    writer.writerow(['Timestamp', 'Temperature setpoint', 'Humidity setpoint', 'Temperature', 'Humidity'])

    logger.info("Data logging STARTED")
    print("Data logging STARTED")
    
    return csvfile

def DY110_log_sensor_data(csvfile, interval=1):
    writer = csv.writer(csvfile)

    while True:
        timestamp = datetime.now().isoformat()
        temperature_setpoint = DY110_read_temperature_setpoint()
        humidity_setpoint = DY110_read_relative_humidity_setpoint()
        temperature = DY110_read_temperature()
        humidity = DY110_read_relative_humidity()

        writer.writerow([timestamp, temperature_setpoint, humidity_setpoint, temperature, humidity])
        csvfile.flush()

        time.sleep(interval)