#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import numpy as np

# 供 cli.py 的 AST 解析使用的帮助信息
HELP = "[202] 构建反向极化 (-FE) 结构 (分数坐标空间反演)"

def run(args):
    print("="*50)
    print("      构建反向极化 (-FE) 结构工具 (分数坐标空间反演)")
    print("="*50)

    # 1. 获取用户输入 (带默认值)
    infile = input("请输入原始结构文件名 [默认: POSCAR]: ").strip()
    if not infile:
        infile = "POSCAR"
        
    if not os.path.exists(infile):
        print(f"[错误] 找不到文件: {infile}")
        return

    outfile = input("请输入输出结构文件名 [默认: POSCAR_NFE]: ").strip()
    if not outfile:
        outfile = "POSCAR_NFE"

    axis_str = input("请输入需要翻转的极化方向 (x, y 或 z) [默认: z]: ").strip().lower()
    if not axis_str:
        axis_str = "z"
        
    axis_dict = {'x': 0, 'y': 1, 'z': 2}
    if axis_str not in axis_dict:
        print("[错误] 极化方向必须是 x, y 或 z。")
        return
    axis_idx = axis_dict[axis_str]

    # 2. 读取 POSCAR
    with open(infile, 'r') as f:
        lines = [l.strip('\n') for l in f.readlines()]

    try:
        # 解析头部
        scale = float(lines[1].strip())
        lattice = np.array([[float(x) for x in lines[i].split()[:3]] for i in range(2, 5)])

        counts = [int(x) for x in lines[6].split()]
        total_atoms = sum(counts)

        coord_idx = 7
        if lines[coord_idx].strip()[0].lower() == 's':
            coord_idx += 1

        is_cartesian = lines[coord_idx].strip()[0].lower() in ['c', 'k']
        coord_idx += 1
    except Exception as e:
        print(f"[错误] 解析 POSCAR 头文件失败，请确认其为标准 VASP5 格式。\n详细错误: {e}")
        return

    # 3. 解析并翻转坐标
    out_lines = lines[:coord_idx] # 复制头部信息

    for i in range(coord_idx, coord_idx + total_atoms):
        parts = lines[i].split()
        coords = np.array([float(x) for x in parts[:3]])
        tail = parts[3:] # 保留 Selective Dynamics 标签 (如 T T T)

        if is_cartesian:
            # 笛卡尔坐标转分数坐标进行翻转
            frac = np.dot(coords, np.linalg.inv(lattice * scale))
        else:
            frac = coords.copy()

        # 核心翻转逻辑：沿指定轴镜像
        frac[axis_idx] = 1.0 - frac[axis_idx]
        
        # 边界处理：将 1.0 重新映射回 0.0，保持在 [0, 1) 范围内
        frac[axis_idx] %= 1.0

        if is_cartesian:
            # 转换回笛卡尔坐标
            new_coords = np.dot(frac, lattice * scale)
        else:
            new_coords = frac

        # 格式化当前行的坐标和尾部标签
        coord_str = f" {new_coords[0]:15.9f}  {new_coords[1]:15.9f}  {new_coords[2]:15.9f}"
        if tail:
            coord_str += "  " + "  ".join(tail)
        out_lines.append(coord_str)

    # 保留文件末尾可能存在的其余信息
    if len(lines) > coord_idx + total_atoms:
        out_lines.extend(lines[coord_idx + total_atoms:])

    # 4. 写入新文件
    with open(outfile, 'w') as f:
        f.write("\n".join(out_lines) + "\n")

    print("-" * 50)
    print(f"成功！已沿 {axis_str.upper()} 轴完成分数坐标镜像。")
    print(f"新的 -FE 结构文件已保存至: {outfile}")
    print("="*50)