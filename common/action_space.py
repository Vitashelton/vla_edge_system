# -*- coding: utf-8 -*-
"""
action_space.py  —  动作空间的【单一真相源】
================================================================================
本文件把《接口契约》第 1 节的动作空间写成可执行代码，被两处共用：
  - 模块1 convert_dataset.py：用 cmd_to_intent() 把录到的 cmd_vel 【反解】成标签
  - 模块3 vla_node.py：用 intent_to_cmd() 把 VLA 输出的意图【正向】变成 cmd_vel

两边共用同一份逻辑 → 训练标签与部署指令严格对称，不会对不上。

底盘关键约束（Ranger Mini V2）：
  - vx≠0 且 ωz≠0 时，若转弯半径 R=|vx|/|ωz| < R_MIN(0.4764m)，底盘会【自动切成
    原地自转】。所以弧线意图的 ωz 必须钳制在 |ωz| <= |vx|/R_MIN 内。
  - 硬上限：线速度 1.5 m/s、角速度 4.8 rad/s（我们的档位远低于此，室内安全）。
"""
from enum import IntEnum


# ---- 7 类核心离散意图（暂不含平移 STRAFE，留作后期扩展）----
class Intent(IntEnum):
    STOP = 0
    FORWARD = 1
    BACKWARD = 2
    FORWARD_LEFT = 3
    FORWARD_RIGHT = 4
    SPIN_LEFT = 5
    SPIN_RIGHT = 6


NUM_INTENTS = 7

# ---- 速度档位：(线速度 m/s, 角速度 rad/s) ----
SPEED_LEVELS = {
    0: {"name": "SLOW",   "v": 0.30, "w": 0.60},
    1: {"name": "NORMAL", "v": 0.60, "w": 1.00},
}
NUM_SPEED_LEVELS = 2

# ---- 底盘约束 ----
R_MIN = 0.4764           # 最小转弯半径 (m)
MAX_LINEAR = 1.5         # 硬上限 (m/s)
MAX_ANGULAR = 4.8        # 硬上限 (rad/s)

# ---- 反解阈值（判定"≈0"以及区分档位）----
VX_EPS = 0.05            # |vx| 小于此视为 0
WZ_EPS = 0.08            # |ωz| 小于此视为 0
VY_EPS = 0.05            # |vy| 小于此视为 0
SPEED_SPLIT_V = 0.45     # |v| 高于此判为 NORMAL，否则 SLOW（介于 0.30 与 0.60 之间）


def clamp_omega(vx: float, wz: float) -> float:
    """把弧线运动的角速度钳制到阿克曼范围内，避免底盘静默切成原地自转。"""
    if abs(vx) < 1e-6:
        return wz
    omega_max = abs(vx) / R_MIN
    return max(-omega_max, min(omega_max, wz))


def intent_to_cmd(intent_id: int, speed_level: int = 1):
    """
    正向映射：离散意图 + 档位 → (vx, vy, wz)。供部署期 vla_node.py 使用。
    返回 dict{vx, vy, wz}（单位 m/s, m/s, rad/s）。
    """
    lvl = SPEED_LEVELS.get(int(speed_level), SPEED_LEVELS[1])
    v, w = lvl["v"], lvl["w"]
    i = Intent(int(intent_id))

    if i == Intent.STOP:
        vx, vy, wz = 0.0, 0.0, 0.0
    elif i == Intent.FORWARD:
        vx, vy, wz = +v, 0.0, 0.0
    elif i == Intent.BACKWARD:
        vx, vy, wz = -v, 0.0, 0.0
    elif i == Intent.FORWARD_LEFT:
        vx, vy, wz = +v, 0.0, clamp_omega(+v, +w)      # 弧线，钳制 ω
    elif i == Intent.FORWARD_RIGHT:
        vx, vy, wz = +v, 0.0, clamp_omega(+v, -w)
    elif i == Intent.SPIN_LEFT:
        vx, vy, wz = 0.0, 0.0, +w                      # 原地自转
    elif i == Intent.SPIN_RIGHT:
        vx, vy, wz = 0.0, 0.0, -w
    else:
        vx, vy, wz = 0.0, 0.0, 0.0

    # 最后再保险性地夹到硬上限
    vx = max(-MAX_LINEAR, min(MAX_LINEAR, vx))
    wz = max(-MAX_ANGULAR, min(MAX_ANGULAR, wz))
    return {"vx": vx, "vy": vy, "wz": wz}


def _speed_level_from_v(linear_mag: float) -> int:
    return 1 if linear_mag >= SPEED_SPLIT_V else 0


def cmd_to_intent(vx: float, vy: float, wz: float):
    """
    反向映射：(vx, vy, wz) → (intent_id, speed_level)。供数据流水线自动打标签。
    返回 (intent_id, speed_level)。无法归类（如出现明显平移）时返回 (-1, -1)，
    由 convert_dataset.py 决定丢弃或告警。
    """
    has_vx = abs(vx) > VX_EPS
    has_wz = abs(wz) > WZ_EPS
    has_vy = abs(vy) > VY_EPS

    # 出现明显横向速度 → 平移（核心意图集未包含），标为未知，交上层处理
    if has_vy and not has_vx:
        return (-1, -1)

    if not has_vx and not has_wz:
        return (int(Intent.STOP), 0)

    if has_vx and not has_wz:
        intent = Intent.FORWARD if vx > 0 else Intent.BACKWARD
        return (int(intent), _speed_level_from_v(abs(vx)))

    if not has_vx and has_wz:
        intent = Intent.SPIN_LEFT if wz > 0 else Intent.SPIN_RIGHT
        return (int(intent), _speed_level_from_v(abs(wz) * R_MIN))  # 用等效线速度估档

    # has_vx and has_wz → 前进弧线
    if vx > 0:
        intent = Intent.FORWARD_LEFT if wz > 0 else Intent.FORWARD_RIGHT
        return (int(intent), _speed_level_from_v(abs(vx)))
    # 后退带转向：核心集未单列，归到 BACKWARD（保守）
    return (int(Intent.BACKWARD), _speed_level_from_v(abs(vx)))


INTENT_NAMES = {int(i): i.name for i in Intent}

if __name__ == "__main__":
    # 自检：正向→反向应当自洽
    for iid in range(NUM_INTENTS):
        for lvl in range(NUM_SPEED_LEVELS):
            c = intent_to_cmd(iid, lvl)
            back = cmd_to_intent(c["vx"], c["vy"], c["wz"])
            print(f"{INTENT_NAMES[iid]:14s} lvl={lvl} -> "
                  f"vx={c['vx']:+.2f} wz={c['wz']:+.2f} -> 反解 {back}")
