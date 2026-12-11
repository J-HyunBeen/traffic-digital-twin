"""판단 모듈(노트북): Mobius에서 교통량을 받아 신호를 결정하고 마인크래프트에 반영한다."""
import json
import time
from collections import deque
from pathlib import Path
import requests
import paho.mqtt.client as mqtt
from mcpi.minecraft import Minecraft
from config import MOBIUS_HOST, HTTP_PORT, MQTT_HOST, MQTT_PORT, MC_HOST, MC_PORT

# ========= Mobius 리소스 이름 =========
CSE_BASE    = "Mobius"
CSE_ID      = "Mobius2"
AE_NAME     = "AIDHBLab-Test"
AE_ID       = f"S{AE_NAME}"
CNT_TRAFFIC = "traffic"
CNT_SIGNAL  = "signal"
SUB_RN      = "sub_traffic"
CLIENT_ID   = "traffic_controller"

# ========= 교차로 좌표 (build_intersection.py가 만든 파일) =========
CFG_PATH = Path(__file__).resolve().parent.parent / "minecraft" / "intersection_config.json"
CFG = json.loads(CFG_PATH.read_text(encoding="utf-8"))

BLOCKS = {
    "car":   (251, 0),   # 흰색 콘크리트
    "green": (251, 5),   # 연두색 콘크리트
    "red":   (251, 14),  # 빨간색 콘크리트
    "empty": (0, 0),     # 공기
}

# ========= 신호 제어 파라미터 =========
WINDOW_SEC    = 3.0   # 최근 3초 이동 평균
DIFF_THRESH   = 1.0   # 대기 도로 평균이 1대 이상 많으면 전환
MIN_GREEN_SEC = 5.0   # 최소 초록불 유지 5초
MAX_WAIT_SEC  = 25.0  # 최대 대기 25초

# ========= 전역 상태 =========
mc = Minecraft.create(MC_HOST, MC_PORT)
history = deque()
current_green = "A"
last_switch_time = time.time()
wait_start_time = None
prev_counts = {"A1": None, "A2": None, "B1": None, "B2": None}


def safe_chat(msg: str):
    try:
        mc.postToChat(msg)
    except Exception:
        mc.postToChat(msg.encode("ascii", "ignore").decode())


def set_signal_blocks(green_road: str):
    sig_a = BLOCKS["green"] if green_road == "A" else BLOCKS["red"]
    sig_b = BLOCKS["green"] if green_road == "B" else BLOCKS["red"]
    for x, y, z in CFG["signal_A"] + CFG["signal_A2"]:
        mc.setBlock(x, y, z, *sig_a)
    for x, y, z in CFG["signal_B"] + CFG["signal_B2"]:
        mc.setBlock(x, y, z, *sig_b)


def set_car_blocks_4way(a1: int, a2: int, b1: int, b2: int):
    mapping = [
        ("A1", a1, CFG["slots_A1"]),
        ("A2", a2, CFG["slots_A2"]),
        ("B1", b1, CFG["slots_B1"]),
        ("B2", b2, CFG["slots_B2"]),
    ]
    for key, val, slots in mapping:
        c = max(0, min(val, len(slots)))
        if c != prev_counts[key]:
            for i, (x, y, z) in enumerate(slots):
                mc.setBlock(x, y, z, *(BLOCKS["car"] if i < c else BLOCKS["empty"]))
            prev_counts[key] = c


def post_signal_cin(green_road: str, reason: str, avg_a: float, avg_b: float):
    url = f"http://{MOBIUS_HOST}:{HTTP_PORT}/{CSE_BASE}/{AE_NAME}/{CNT_SIGNAL}"
    headers = {
        "Accept": "application/json",
        "X-M2M-RI": f"ri-sig-{int(time.time()*1000)}",
        "X-M2M-Origin": AE_ID,
        "Content-Type": "application/vnd.onem2m-res+json; ty=4",
    }
    con_data = {
        "초록신호": f"{green_road}도로",
        "사유": reason,
        "평균_A": round(avg_a, 1),
        "평균_B": round(avg_b, 1),
        "시각": time.strftime("%H:%M:%S"),
    }
    payload = {"m2m:cin": {"con": json.dumps(con_data, ensure_ascii=False)}}
    try:
        res = requests.post(url, headers=headers, json=payload, timeout=3)
        if res.status_code not in (200, 201):
            print(f"[신호전송 경고] {res.status_code} {res.text}")
    except Exception as e:
        print(f"[신호전송 오류] {e}")


def evaluate_and_update(count_a: int, count_b: int, a1: int, a2: int, b1: int, b2: int):
    global current_green, last_switch_time, wait_start_time
    now = time.time()

    set_car_blocks_4way(a1, a2, b1, b2)

    history.append((now, count_a, count_b))
    while history and (now - history[0][0]) > WINDOW_SEC:
        history.popleft()

    avg_a = sum(x[1] for x in history) / len(history)
    avg_b = sum(x[2] for x in history) / len(history)

    waiting_road = "B" if current_green == "A" else "A"
    waiting_count = count_b if waiting_road == "B" else count_a
    avg_curr = avg_a if current_green == "A" else avg_b
    avg_wait = avg_b if waiting_road == "B" else avg_a

    if waiting_count > 0:
        if wait_start_time is None:
            wait_start_time = now
    else:
        wait_start_time = None

    elapsed_green = now - last_switch_time
    elapsed_wait = (now - wait_start_time) if wait_start_time is not None else 0.0

    switch_reason = None
    if elapsed_green >= MIN_GREEN_SEC:
        if wait_start_time is not None and elapsed_wait >= MAX_WAIT_SEC:
            switch_reason = f"최대 대기시간 초과 ({int(MAX_WAIT_SEC)}초)"
        elif (avg_wait - avg_curr) >= DIFF_THRESH:
            switch_reason = f"대기 도로 차량 혼잡 ({DIFF_THRESH:.0f}대 이상 차이)"

    if switch_reason:
        prev_green = current_green
        current_green = waiting_road
        last_switch_time = now
        wait_start_time = None
        set_signal_blocks(current_green)
        post_signal_cin(current_green, switch_reason, avg_a, avg_b)
        msg = f"[신호 변경] {prev_green}도로 -> {current_green}도로 초록불! ({switch_reason}) | 평균 A:{avg_a:.1f}대, B:{avg_b:.1f}대"
        print(msg)
        safe_chat(msg)
    else:
        print(
            f"[교통량] A도로:{count_a}대(위{a1},아래{a2}) B도로:{count_b}대(왼{b1},오른{b2}) "
            f"| 평균 A:{avg_a:.1f} B:{avg_b:.1f} | 신호:{current_green}도로 초록불({elapsed_green:.0f}초) | 대기:{elapsed_wait:.0f}초"
        )


def ensure_subscription():
    url = f"http://{MOBIUS_HOST}:{HTTP_PORT}/{CSE_BASE}/{AE_NAME}/{CNT_TRAFFIC}"
    headers = {
        "Accept": "application/json",
        "X-M2M-RI": "ri-sub-traffic",
        "X-M2M-Origin": AE_ID,
        "Content-Type": "application/vnd.onem2m-res+json; ty=23",
    }
    payload = {
        "m2m:sub": {
            "rn": SUB_RN,
            "enc": {"net": [3]},
            "nu": [f"mqtt://{MQTT_HOST}/{AE_ID}?ct=json"],
            "exc": 0,
        }
    }
    res = requests.post(url, headers=headers, json=payload, timeout=5)
    if res.status_code == 201:
        print("[구독] Mobius 구독 생성 완료")
    elif res.status_code == 409:
        print("[구독] 기존 구독 사용 -> 정상")
    else:
        print(f"[구독 오류] {res.status_code} {res.text}")


def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())
        cin = payload["pc"]["m2m:sgn"]["nev"]["rep"]["m2m:cin"]
        con = cin["con"]
        data = json.loads(con) if isinstance(con, str) else con
        if "A" in data and "B" in data:
            ca = int(data["A"])
            cb = int(data["B"])
            a1 = int(data.get("A1", (ca + 1) // 2))
            a2 = int(data.get("A2", ca // 2))
            b1 = int(data.get("B1", (cb + 1) // 2))
            b2 = int(data.get("B2", cb // 2))
            evaluate_and_update(ca, cb, a1, a2, b1, b2)
    except Exception as e:
        print(f"[파싱 오류] {e}")


if __name__ == "__main__":
    print(f"[초기화] 마인크래프트({MC_HOST}:{MC_PORT}) 연결 완료 -> 초기 신호: A도로 초록불")
    set_signal_blocks("A")
    set_car_blocks_4way(0, 0, 0, 0)
    post_signal_cin("A", "초기화", 0.0, 0.0)
    safe_chat("[시스템] 실시간 교통 신호 디지털 트윈 시작 (초기 신호: A도로 초록불)")

    ensure_subscription()

    if hasattr(mqtt, "CallbackAPIVersion"):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=CLIENT_ID, clean_session=True)
    else:
        client = mqtt.Client(client_id=CLIENT_ID, clean_session=True)

    client.on_message = on_message
    client.connect(MQTT_HOST, MQTT_PORT, 60)

    topic = f"/oneM2M/req/{CSE_ID}/{AE_ID}/json"
    client.subscribe(topic, qos=0)
    print(f"[MQTT] 구독 시작: {topic}")

    client.loop_forever()
