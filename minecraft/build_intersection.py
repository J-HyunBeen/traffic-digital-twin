"""가상 교차로 생성(데스크톱): 플레이어가 서 있는 위치를 중심으로 교차로를 만든다.

주의: 주변 45 x 45칸의 블록을 지우고 새로 만든다.
"""
import json
from pathlib import Path
from mcpi.minecraft import Minecraft

mc = Minecraft.create("localhost", 4711)

pos = mc.player.getTilePos()
cx, cy, cz = pos.x, pos.y, pos.z

RADIUS = 22  # 교차로 전체 반경 (45 x 45 크기)

# 블록 ID (Spigot + RaspberryJuice 콘크리트 251번)
AIR = (0, 0)
GRASS = (2, 0)
DIRT = (3, 0)
ASPHALT = (251, 15)   # 검은색 콘크리트 (도로)
CENTER = (251, 4)     # 노란색 콘크리트 (중앙선)
WHITE = (251, 0)      # 흰색 콘크리트 (횡단보도)
SIDEWALK = (251, 8)   # 밝은 회색 콘크리트 (인도)

# 1. 현재 위치 주변 평지화
mc.setBlocks(cx - RADIUS, cy, cz - RADIUS, cx + RADIUS, cy + 15, cz + RADIUS, *AIR)
mc.setBlocks(cx - RADIUS, cy - 3, cz - RADIUS, cx + RADIUS, cy - 2, cz + RADIUS, *DIRT)
mc.setBlocks(cx - RADIUS, cy - 1, cz - RADIUS, cx + RADIUS, cy - 1, cz + RADIUS, *GRASS)

# 2. 인도 깔기 (도로 양옆 2칸씩 여유)
mc.setBlocks(cx - 5, cy - 1, cz - RADIUS, cx + 5, cy - 1, cz + RADIUS, *SIDEWALK)
mc.setBlocks(cx - RADIUS, cy - 1, cz - 5, cx + RADIUS, cy - 1, cz + 5, *SIDEWALK)

# 3. 7칸 십자 도로 깔기 (폭 7칸: 중심 기준 -3 ~ +3)
mc.setBlocks(cx - 3, cy - 1, cz - RADIUS, cx + 3, cy - 1, cz + RADIUS, *ASPHALT)  # A도로 (남북)
mc.setBlocks(cx - RADIUS, cy - 1, cz - 3, cx + RADIUS, cy - 1, cz + 3, *ASPHALT)  # B도로 (동서)

# 4. 노란 중앙선 (중심 교차로 7x7 영역 바깥쪽에만 1칸씩)
mc.setBlocks(cx, cy - 1, cz - RADIUS, cx, cy - 1, cz - 7, *CENTER)
mc.setBlocks(cx, cy - 1, cz + 7, cx, cy - 1, cz + RADIUS, *CENTER)
mc.setBlocks(cx - RADIUS, cy - 1, cz, cx - 7, cy - 1, cz, *CENTER)
mc.setBlocks(cx + 7, cy - 1, cz, cx + RADIUS, cy - 1, cz, *CENTER)

# 5. 횡단보도
for offset in (-2, 0, 2):
    mc.setBlock(cx + offset, cy - 1, cz - 5, *WHITE)
    mc.setBlock(cx + offset, cy - 1, cz + 5, *WHITE)
    mc.setBlock(cx - 5, cy - 1, cz + offset, *WHITE)
    mc.setBlock(cx + 5, cy - 1, cz + offset, *WHITE)

# 6. 정지선 신호 좌표 & 차량 대기 칸 좌표 저장
config = {
    "center": [cx, cy, cz],
    "signal_A":  [[cx + d, cy - 1, cz - 7] for d in (-3, -2, -1)],
    "signal_A2": [[cx + d, cy - 1, cz + 7] for d in (1, 2, 3)],
    "slots_A1":  [[cx + 2, cy, cz + 9 + i * 2] for i in range(6)],   # 위쪽 도로
    "slots_A2":  [[cx - 2, cy, cz - 9 - i * 2] for i in range(6)],   # 아래쪽 도로
    "signal_B":  [[cx - 7, cy - 1, cz + d] for d in (1, 2, 3)],
    "signal_B2": [[cx + 7, cy - 1, cz + d] for d in (-3, -2, -1)],
    "slots_B1":  [[cx + 9 + i * 2, cy, cz - 2] for i in range(6)],   # 왼쪽 도로
    "slots_B2":  [[cx - 9 - i * 2, cy, cz + 2] for i in range(6)],   # 오른쪽 도로
}

with open(Path(__file__).with_name("intersection_config.json"), "w", encoding="utf-8") as f:
    json.dump(config, f, indent=2)

mc.postToChat("Concrete crossroad created!")
print("콘크리트 교차로 생성 완료! 중심 좌표:", cx, cy, cz)
