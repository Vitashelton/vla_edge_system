# -*- coding: utf-8 -*-
"""
scheduler.py  —  模块3-5：进程资源调度（避免推理抢占传感器/底盘进程）
================================================================================
创新点4③ 的"进程级"部分：给 VLA 推理进程设置 niceness 与 CPU 亲和，把它约束在
指定核上、降低优先级，确保 Mid360/底盘/安全层这些实时性更强的进程不被抢占。

两种用法：
  1) 作为库：在 vla_node.py 启动时调用 apply_self_limits()
  2) 作为命令：对已运行的 PID 施加限制
     python3 scheduler.py --pid 12345 --nice 10 --cpus 4 5
设计原则：调度优先级应【低于】底盘/传感器进程；本脚本只降自己，不动别人。
"""
import argparse
import os

try:
    import psutil
    _HAS_PSUTIL = True
except Exception:
    _HAS_PSUTIL = False


def apply_limits(pid=None, nice=10, cpus=None):
    pid = pid or os.getpid()
    # 1) niceness：值越大优先级越低（0~19）。推理设较大值，给实时进程让路。
    try:
        os.setpriority(os.PRIO_PROCESS, pid, nice)
        print(f"[调度] PID {pid} niceness -> {nice}")
    except Exception as e:
        print("[调度] 设 niceness 失败：", e)

    # 2) CPU 亲和：把推理钉在指定核，与传感器/底盘核错开。
    if cpus:
        if _HAS_PSUTIL:
            try:
                psutil.Process(pid).cpu_affinity(list(cpus))
                print(f"[调度] PID {pid} CPU 亲和 -> {list(cpus)}")
            except Exception as e:
                print("[调度] 设 CPU 亲和失败：", e)
        else:
            try:
                os.sched_setaffinity(pid, set(cpus))
                print(f"[调度] PID {pid} CPU 亲和 -> {set(cpus)}")
            except Exception as e:
                print("[调度] 设 CPU 亲和失败：", e)


def apply_self_limits(nice=10, cpus=None):
    apply_limits(os.getpid(), nice, cpus)

# 进阶（可选）：用 cgroup v2 给推理进程设 CPU/内存配额（需 root）：
#   sudo mkdir /sys/fs/cgroup/vla
#   echo "50000 100000" | sudo tee /sys/fs/cgroup/vla/cpu.max   # 限 50% 单核
#   echo <PID> | sudo tee /sys/fs/cgroup/vla/cgroup.procs
# 论文里可把"无调度 / nice / cgroup 配额"作为三档对比（实验3）。


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--pid", type=int, default=None)
    p.add_argument("--nice", type=int, default=10)
    p.add_argument("--cpus", type=int, nargs="+", default=None)
    a = p.parse_args()
    apply_limits(a.pid, a.nice, a.cpus)
