"""
example_optimized.py

Esempio minimo di utilizzo di ACS_DY110_optimized.py per far partire un
test con la camera climatica ACS DY110, loggare i dati su CSV e fermare
tutto in modo pulito.

Vedi README.md per la guida completa.

ATTENZIONE: questo script invia comandi reali alla camera climatica
(accensione, impostazione setpoint, spegnimento). Eseguirlo solo quando
la camera è raggiungibile in rete e si intende davvero agire su di essa.
"""

import os
import time
import logging
from datetime import datetime
from threading import Thread, Event

from ACS_DY110_optimized import (
    DY110_read_alarms,
    DY110_read_status,
    DY110_start_chamber,
    DY110_stop_chamber,
    DY110_log_sensor_data,
    create_data_file,
)

# --- logging su file, come in test_program.py ---------------------------
os.makedirs("logs", exist_ok=True)
filename_time_date = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
logging.basicConfig(
    filename=f"logs/{filename_time_date}_log_DY110_climate_chamber.log",
    level=logging.INFO,
    format='%(asctime)s %(levelname)-8s %(message)s',
    datefmt='%m/%d/%Y %I:%M:%S %p',
)
logger = logging.getLogger(__name__)


if __name__ == "__main__":
    # 1) Controlla che non ci siano allarmi attivi prima di fare altro.
    alarms = DY110_read_alarms()
    print("Allarmi attivi:", alarms)

    # 2) Avvia la camera: -20 degC, 20% RH, rampe al massimo.
    DY110_start_chamber(temp_setpoint=-20, rh_setpoint=20)

    # 3) Logga temperatura/umidità/setpoint su CSV ogni secondo, in un
    #    thread separato, finché non decidiamo di fermarlo.
    stop_logging = Event()
    csvfile = create_data_file()
    logging_thread = Thread(
        target=DY110_log_sensor_data,
        args=(csvfile, 1, stop_logging),
    )
    logging_thread.start()

    try:
        # Sostituire con la durata/condizione reale del test.
        time.sleep(60)
    finally:
        # 4) Ferma sempre il logging e chiudi il file in modo pulito.
        stop_logging.set()
        logging_thread.join()
        csvfile.close()

        # 5) Spegni la camera.
        DY110_stop_chamber()

    print("Fatto. Stato finale:", DY110_read_status())
