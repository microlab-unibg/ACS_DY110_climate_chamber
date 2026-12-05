from ACS_DY110 import *
import logging
import time
from threading import Thread
from datetime import datetime

filename_time_date = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
logger = logging.getLogger(__name__)
logging.basicConfig(filename='logs/'+str(filename_time_date)+'_log_DY110_climate_chamber.log', level=logging.INFO, format='%(asctime)s %(levelname)-8s %(message)s',  datefmt='%m/%d/%Y %I:%M:%S %p')

logger.info('Test program started')

temp_setpoint = -20
temp_slope = 0.5
rh_setpoint = 20
rh_slope = 0.9

# DY110_turn_off_climate_chamber()
# time.sleep(5)

# time.sleep(5)

# DY110_turn_on_temperature_humidity_control()
# time.sleep(5)

# DY110_turn_on_climate_chamber()
# time.sleep(10)

# temp_rh_meas = DY110_read_current_temperature_RH()

# while temp_rh_meas[42]<temp_setpoint:
#     temp_rh_meas = DY110_read_current_temperature_RH()
#     print("\nTemperature: %.4f"%temp_rh_meas[42])
#     print("   Humidity: %.4f"%temp_rh_meas[43])
#     time.sleep(1)

# DY110_turn_off_climate_chamber()

# print("\n")
# print(DY110_read_status())
# print(DY110_read_control_status())

# print("\n")
# print(DY110_is_temperature_control_on())
# print(DY110_is_humidity_control_on())
# print(DY110_is_chamber_on())

# print("\n")
# print(DY110_read_temperature())
# print(DY110_read_relative_humidity())
# print(DY110_read_low_stage_suction_pressure())
# print(DY110_read_low_stage_discharge_pressure())

# print("\n")
# print(DY110_read_setpoints())
# print(DY110_read_temperature_setpoint())
# print(DY110_read_temperature_slope_setpoint())
# print(DY110_read_relative_humidity_setpoint())
# print(DY110_read_relative_humidity_slope_setpoint())

# print("\n")
# print(DY110_read_alarms())
# DY110_reset_alarms()
# print(DY110_read_alarms())

# DY110_turn_on_temperature_control()
# time.sleep(5)
# DY110_turn_off_temperature_control()
# time.sleep(5)

# DY110_turn_on_humidity_control()
# time.sleep(5)
# DY110_turn_off_humidity_control()
# time.sleep(5)

# DY110_deactivate_dehumidification()
# time.sleep(5)
# DY110_activate_dehumidification()

# DY110_set_temperature_humidity_setpoints(temp_setpoint, temp_slope, rh_setpoint, rh_slope)

# print("\n")
# print(DY110_read_temperature_setpoint())
# print(DY110_read_temperature_slope_setpoint())
# print(DY110_read_relative_humidity_setpoint())
# print(DY110_read_relative_humidity_slope_setpoint())

# DY110_turn_off_temperature_control()
# DY110_turn_off_temperature_control()
# time.sleep(5)

# DY110_turn_on_temperature_control()
# time.sleep(5)
# DY110_turn_on_humidity_control()

# DY110_turn_off_temperature_control()
# time.sleep(5)
# DY110_turn_off_temperature_control()
# time.sleep(5)

# DY110_turn_on_climate_chamber()
# DY110_turn_off_climate_chamber()

# DY110_turn_on_temperature_humidity_control()
# time.sleep(5)
# DY110_turn_off_temperature_humidity_control()

# DY110_start_chamber(20, 30, 0.5, 0.8, 1)

# DY110_activate_dehumidification()
# time.sleep(5)
# DY110_activate_dehumidification()
# time.sleep(5)
# DY110_activate_dehumidification()

# Create and start the logging thread
logging_thread = Thread(target=DY110_log_sensor_data, args=(create_data_file(), 1))
logging_thread.start()

logger.info('Test program finished')