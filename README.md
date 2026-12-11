# 실시간 교통량 인식 기반 교차로 신호 제어 디지털 트윈 시스템

축소 교차로의 차량을 카메라로 인식하고, 교통량에 따라 신호를 결정하여 마인크래프트 가상 교차로에 실시간으로 반영하는 시스템이다.

한신대학교 자율지능IoT시스템 기말 프로젝트

![시스템 구조](images/architecture.png)

## 동작 과정

1. **디바이스**: 라즈베리파이 5가 스마트폰(DroidCam) 영상에서 MediaPipe로 차량을 검출하고, 네 방향 도로(A1, A2, B1, B2)의 차량 대수를 1초마다 &Cube로 보낸다.
2. **IoT 서버**: &Cube가 Mobius의 `traffic` 컨테이너에 저장하고, Mobius가 MQTT 구독 알림으로 판단 모듈에 전달한다.
3. **판단 모듈**: 아래 기준에 따라 신호를 결정하고, 결과를 Mobius의 `signal` 컨테이너에 저장한다.
4. **마인크래프트**: 차량 블록과 신호 블록을 갱신하고, 전환 사유를 채팅창에 표시한다.

### 신호 판단 기준

| 항목 | 값 | 역할 |
|---|---|---|
| 이동 평균 구간 | 최근 3초 | 순간적인 오검출·누락의 영향 완화 |
| 전환 기준 차이 | 1대 이상 | 대기 도로가 더 혼잡할 때 신호 전환 |
| 최소 녹색 시간 | 5초 | 잦은 신호 전환 방지 |
| 최대 대기 시간 | 25초 | 한쪽 도로 차량의 무한 대기 방지 |

## 폴더 구성

| 파일 | 실행 장비 | 역할 |
|---|---|---|
| `device/traffic_detector.py` | 라즈베리파이 5 | 차량 인식, 도로별 대수 계산, &Cube로 전송 |
| `controller/traffic_controller.py` | 노트북 | 교통량 수신, 신호 판단, 마인크래프트 제어 |
| `minecraft/build_intersection.py` | 데스크톱 | 가상 교차로 생성, 좌표 파일 저장 |
| `minecraft/intersection_config.json` | - | 신호 블록과 차량 대기 칸의 좌표 |

## 실행 환경

| 장비 | 소프트웨어 |
|---|---|
| 라즈베리파이 5 | Raspberry Pi OS (64-bit), Python 3.13, MediaPipe 1.2.3, OpenCV 5.1.0, nCube-Thyme-Nodejs 2.3.3 |
| 스마트폰 | DroidCam |
| 노트북 | Windows 11, Python 3.9.12, Node.js 22.19.0, Mobius 2.4.36, MySQL 8.0, Mosquitto 2.0.22 |
| 데스크톱 | Windows 11, Java 25.0.5, Spigot, RaspberryJuice 1.12.1 |

## 실행 방법

### 1. 준비

- `device`와 `controller` 폴더의 `config.example.py`를 `config.py`로 복사하고, 자신의 IP 주소로 바꾼다.
- 폴더별로 필요한 패키지를 설치한다. (`pip install -r requirements.txt`)
- [MediaPipe Object Detector](https://ai.google.dev/edge/mediapipe/solutions/vision/object_detector) 페이지에서 EfficientDet-Lite2 모델을 받아 `device/efficientdet_lite2.tflite`로 저장한다.
- &Cube(nCube-Thyme-Nodejs)의 `conf.js`를 다음과 같이 바꾼다.

| 항목 | 값 |
|---|---|
| `cse.host` | Mobius 서버 IP |
| `ae.name` / `ae.id` | `AIDHBLab-Test` / `SAIDHBLab-Test` |
| `cnt_arr[0].name` | `traffic` |
| `cnt_arr[1].name` | `signal` |

### 2. 가상 교차로 생성 (데스크톱, 처음 한 번)

마인크래프트에 접속해 교차로를 만들 곳에 선 뒤 실행한다. **주변 45 × 45칸의 블록이 지워지므로** 빈 곳에서 실행한다.

```
cd minecraft
python build_intersection.py
```

새로 만들어진 `intersection_config.json`을 노트북의 `minecraft` 폴더에도 복사한다.

### 3. 시스템 실행

| 순서 | 장비 | 명령 |
|---|---|---|
| 1 | 데스크톱 | Spigot 서버 실행 후 마인크래프트 접속 |
| 2 | 노트북 | MySQL, Mosquitto 실행 후 Mobius 폴더에서 `node mobius.js` |
| 3 | 라즈베리파이 | nCube-Thyme-Nodejs 폴더에서 `node thyme.js` |
| 4 | 라즈베리파이 | `device` 폴더에서 `python traffic_detector.py` |
| 5 | 노트북 | `controller` 폴더에서 `python traffic_controller.py` |

## 실행 결과

![신호 전환 결과](images/result.png)

## 사용한 오픈소스

- [MediaPipe](https://ai.google.dev/edge/mediapipe/solutions/vision/object_detector)
- [Mobius](https://github.com/IoTKETI/Mobius)
- [nCube-Thyme-Nodejs](https://github.com/IoTKETI/nCube-Thyme-Nodejs)
- [RaspberryJuice](https://github.com/zhuowei/RaspberryJuice)
