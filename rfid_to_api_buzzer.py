import time, requests
import RPi.GPIO as GPIO
from mfrc522 import SimpleMFRC522

API = "http://localhost:5000/register"

# ---- Buzzer passivo (PWM) no GPIO18 ----
BUZZER_PIN = 18
GPIO.setwarnings(False)
GPIO.setmode(GPIO.BCM)
GPIO.setup(BUZZER_PIN, GPIO.OUT)
buzzer = GPIO.PWM(BUZZER_PIN, 2000)  # 2 kHz
buzzer.stop()

def beep_ok(d=0.12):
    buzzer.start(50); time.sleep(d); buzzer.stop()

def beep_erro():
    for _ in range(2):
        buzzer.start(50); time.sleep(0.08)
        buzzer.stop(); time.sleep(0.08)

# ---- RFID ----
reader = SimpleMFRC522()  # se estiver em CE1, ajuste a lib ou use SimpleMFRC522(bus=0, device=1) se suportado

print("Aproxime a TAG... (Ctrl+C para sair)")
try:
    ultimo = None
    t_ultimo = 0
    while True:
        tag = reader.read_id_no_block()
        if tag:
            # debounce: evita múltiplos registros da mesma tag encostada
            agora = time.time()
            if tag != ultimo or (agora - t_ultimo) > 1.0:
                try:
                    r = requests.post(API, json={"tag": str(tag)})
                    if r.ok:
                        print("OK →", r.json())
                        beep_ok()
                        ultimo, t_ultimo = tag, agora
                    else:
                        print("ERRO API:", r.status_code, r.text)
                        beep_erro()
                except Exception as e:
                    print("Falha rede/API:", e)
                    beep_erro()
            time.sleep(0.2)
        else:
            time.sleep(0.05)
except KeyboardInterrupt:
    pass
finally:
    buzzer.stop()
    GPIO.cleanup()
