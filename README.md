# ACS DY110 — camera climatica (libreria Python)

Libreria Python per pilotare via rete la camera climatica **ACS DY110**
(controllore WinKratos 4, protocollo **S7 Fetch/Write** su TCP) del Microlab:
leggere temperatura, umidità, pressioni e allarmi; accendere/spegnere la
camera e i controlli; impostare i setpoint; loggare i dati su CSV.

Questa guida è pensata per chi non ha mai usato la libreria.

## 1. Cosa c'è nella repo

| File | Cos'è |
|---|---|
| `ACS_DY110.py` | La libreria. Da importare nei tuoi script. |
| `example.py` | Esempio pulito ed **eseguibile** di un test completo: controllo allarmi, avvio camera, logging su CSV in un thread, spegnimento. Punto di partenza consigliato per un nuovo script. |
| `legacy/` | Versione precedente della libreria e il relativo script di prova, mantenuti per compatibilità con script già esistenti che la usano ancora. Per nuovi script, usare sempre `ACS_DY110.py` in cima alla repo. |

Non servono pacchetti esterni: solo libreria standard di Python 3
(`socket`, `struct`, `csv`, `logging`, `threading`, ...).

## 2. Prerequisiti

- Un PC collegato alla **stessa rete/subnet** del PLC della camera
  climatica (IP di default nella libreria: `10.20.0.65`, porta lettura
  `2000`, porta scrittura `2001`).
- Python 3 (nessuna dipendenza da installare).
- La camera accesa e il WinKratos in funzione (non serve avere
  WinKratos aperto sullo schermo: la libreria parla direttamente con il
  PLC via TCP).

Se gli script non si connettono, il problema è quasi sempre di rete:
vedi la sezione "Problemi comuni" più sotto.

## 3. Avvio rapido

Copia `ACS_DY110.py` nella cartella del tuo script e importa tutto con:

```python
from ACS_DY110 import *
```

### Leggere lo stato

```python
print(DY110_read_temperature())          # temperatura attuale [°C]
print(DY110_read_relative_humidity())    # umidità relativa attuale [%]
print(DY110_read_setpoints())            # [T_setpoint, T_slope, RH_setpoint, RH_slope]
print(DY110_read_alarms())               # lista di stringhe, vuota se nessun allarme
```

### Accendere la camera con un setpoint

```python
DY110_start_chamber(temp_setpoint=-20, rh_setpoint=20)
# equivalente a: reset allarmi -> imposta setpoint -> attiva controllo
# temperatura/umidità -> (de)umidificazione -> accende la camera
```

### Spegnere la camera

```python
DY110_stop_chamber()
```

### Impostare solo i setpoint (camera già accesa)

```python
DY110_set_temperature_humidity_setpoints(
    temp_setpoint=25, temp_slope=0.5, rh_setpoint=40, rh_slope=0.9
)
# temp_setpoint: -40..180 °C | rh_setpoint: 10..98 % | slope >= 0 (0 = massima)
```

### Loggare dati su CSV mentre il test gira

```python
from threading import Thread, Event

stop_logging = Event()
csvfile = create_data_file()  # crea data/<timestamp>_data_DY110_climate_chamber.csv
t = Thread(target=DY110_log_sensor_data, args=(csvfile, 1, stop_logging))
t.start()

# ... fai partire il test, aspetta, ecc. ...

stop_logging.set()   # ferma il logging in modo pulito
t.join()
csvfile.close()
```

Per un esempio completo con tutti questi pezzi assieme, apri
`example.py`.

## 4. Controllare sempre gli allarmi

Prima di avviare un test (e se qualcosa non torna durante un test),
controlla sempre:

```python
alarms = DY110_read_alarms()
if alarms:
    print("Allarmi attivi:", alarms)
```

Se ci sono allarmi attivi, la camera potrebbe non eseguire i comandi
come ci si aspetta. Per azzerarli (quando la causa è stata risolta):

```python
DY110_reset_alarms()
```

## 5. Problemi comuni

- **`Socket error: [Errno ...] timed out` oppure `Connection refused`**
  → Il PC non è sulla stessa rete del PLC, oppure la camera/WinKratos è
  spenta, oppure l'IP è cambiato. Controlla `PLC_IP` in cima al file
  (`10.20.0.65` di default) e la connessione di rete.
- **Le funzioni restituiscono `None`** → c'è stato un errore di rete
  durante quella chiamata (stampato/loggato come `Socket error: ...`).
  Non è un crash: puoi semplicemente riprovare.
- **Il logging su CSV non si ferma** → passa uno `stop_event` a
  `DY110_log_sensor_data` (vedi §3) invece di uccidere il processo.
- **Le cartelle `data/` o `logs/` non esistono** → `create_data_file()`
  crea da sola la cartella `data/`; per i log con `logging.basicConfig`
  (vedi `example.py`) la cartella `logs/` va creata una volta con
  `os.makedirs("logs", exist_ok=True)`, già incluso nell'esempio.

## 6. Note di sicurezza

- Non lasciare la camera accesa e incustodita senza aver verificato gli
  allarmi e i setpoint.
- `DY110_turn_off_climate_chamber()` legge prima lo stato corrente del
  controllo temperatura/umidità per non alterarlo spegnendo solo la
  camera: se la lettura fallisce (errore di rete), lo spegnimento
  procede comunque assumendo "controllo spento". In caso di dubbio,
  controlla sempre lo stato (`DY110_read_control_status()`,
  `DY110_is_chamber_on()`) dopo aver inviato un comando.
- Il timeout di rete di default è 6 secondi (`SOCKET_TIMEOUT` in
  `ACS_DY110.py`): se la rete è lenta/instabile, le chiamate possono
  bloccarsi fino a quel tempo prima di segnalare un errore.
