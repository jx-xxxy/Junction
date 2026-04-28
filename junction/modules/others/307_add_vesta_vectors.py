#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import numpy as np
import argparse

HELP = "[307] 顺电-铁电原子位移可视化 (写入 VESTA) - 带阈值过滤与宏观极化"

def setup_readline_completion():
    try:
        import readline
        import glob
        def path_completer(text, state):
            options = glob.glob(text + '*')
            if state < len(options):
                return options[state]
            else:
                return None
        readline.set_completer(path_completer)
        if 'libedit' in readline.__doc__:
            readline.parse_and_bind("bind ^I rl_complete")
        else:
            readline.parse_and_bind("tab: complete")
    except ImportError:
        pass

def read_vasp_structure(filename):
    """读取 VASP 结构，返回晶格矩阵和分数坐标"""
    with open(filename, 'r') as f:
        lines = f.readlines()
    scale = float(lines[1].strip())
    lattice = np.array([[float(x) for x in l.split()[:3]] for l in lines[2:5]]) * scale
    
    start_line = 7
    if lines[7].strip().lower().startswith('s'):
        start_line = 8
        
    is_direct = lines[start_line].strip().lower().startswith('d')
    counts = [int(x) for x in lines[6].split()]
    total_atoms = sum(counts)
    
    coord_data_start = start_line + 1
    coords = np.array([[float(x) for x in lines[coord_data_start + i].split()[:3]] for i in range(total_atoms)])
    
    if not is_direct:
        inv_lat = np.linalg.inv(lattice)
        coords = np.dot(coords, inv_lat)
        
    coords = coords % 1.0
    return lattice, coords

def run(args):
    print("="*70)
    print(" Junction 307: VESTA 铁电位移自动渲染器 (P 1 / 对称性兼容)")
    print("="*70)

    setup_readline_completion()

    pe_file = input("[输入] 顺电相/参考相 (PE) 文件名 [POSCAR_PE]: ").strip() or "POSCAR_PE"
    fe_file = input("[输入] 铁电相/畸变相 (FE) 文件名 [POSCAR_FE]: ").strip() or "POSCAR_FE"
    vesta_file = input("[输入] 已调好样式的 .vesta 模板文件名: ").strip()

    if not (os.path.exists(pe_file) and os.path.exists(fe_file) and os.path.exists(vesta_file)):
        print("[-] 错误：找不到指定的文件，请检查。")
        return

    # 获取物理参数配置
    threshold_str = input("\n[参数] 请输入位移过滤阈值 (Å) [默认 0.01，小于此位移将不画箭头]: ").strip()
    threshold = float(threshold_str) if threshold_str else 0.01
    
    scale_str = input("[参数] 请输入局域红色箭头放大倍数 [默认 3.0]: ").strip()
    scale_factor = float(scale_str) if scale_str else 3.0

    p_vec_str = input("[参数] 是否添加全局极化大箭头？请输入 [u v w] (例如 0 0 2)，直接回车则跳过: ").strip()

    print("\n=> 正在解析结构与计算位移...")
    lat_fe, coords_fe = read_vasp_structure(fe_file)
    lat_pe, coords_pe = read_vasp_structure(pe_file)

    if len(coords_fe) != len(coords_pe):
        print("[-] 错误：PE 和 FE 的原子数量不一致！")
        return

    # 计算位移分数坐标 ds = FE - PE
    ds_frac = coords_fe - coords_pe
    ds_frac = ds_frac - np.round(ds_frac) # 周期性边界折叠
    
    # 转换为笛卡尔坐标以计算真实的绝对位移距离 (Å)
    ds_cart = np.dot(ds_frac, lat_fe)
    dist_cart = np.linalg.norm(ds_cart, axis=1)

    # ---------------------------------------------------------
    # 解析并修改 VESTA 文件
    # ---------------------------------------------------------
    with open(vesta_file, 'r') as f:
        vesta_lines = f.readlines()

    sites = []
    in_struc = False
    
    # 1. 提取 VESTA 中定义的非等效位点
    for line in vesta_lines:
        if line.strip() == "STRUC":
            in_struc = True
            continue
        if in_struc:
            parts = line.split()
            if len(parts) >= 7 and parts[0].isdigit() and parts[0] != '0':
                site_id = int(parts[0])
                x, y, z = float(parts[4]), float(parts[5]), float(parts[6])
                sites.append((site_id, x, y, z))
            elif parts[:1] == ['0']: 
                break

    print(f"=> 从 VESTA 模板中检测到 {len(sites)} 个独立对称位点。")

    # 2. 生成矢量区块
    vect_lines = ["VECT\n"]
    vectr_lines = ["VECTR\n"]
    valid_arrows = 0
    
    for site_id, x, y, z in sites:
        # 在 FE 坐标中寻找对应的真实原子
        site_coord = np.array([x, y, z])
        diff = coords_fe - site_coord
        diff = diff - np.round(diff)
        dist = np.linalg.norm(np.dot(diff, lat_fe), axis=1)
        closest_idx = np.argmin(dist)
        
        # 提取真实物理位移
        real_dist = dist_cart[closest_idx]
        
        # [核心]：噪声过滤
        if real_dist < threshold:
            continue
            
        valid_arrows += 1
        u, v, w = ds_frac[closest_idx] * scale_factor
        
        # 写入局域红色位移箭头 (RGB 220 20 20)
        vect_lines.append(f" {site_id}  {u:.6f}  {v:.6f}  {w:.6f}  0\n")
        vectr_lines.append(f" {site_id}  {site_id}  0.15  220 20 20  1\n")

    print(f"=> 过滤掉小于 {threshold} Å 的噪声后，共生成 {valid_arrows} 组非等效位移矢量。")

    # 3. 处理全局极化宏观箭头 (伪装者战术)
    if p_vec_str:
        try:
            pu, pv, pw = map(float, p_vec_str.split())
            dummy_site_id = 999
            
            # 在 STRUC 的 0 0 0 0... 结束符前注入伪原子 X
            struc_end_idx = next(i for i, l in enumerate(vesta_lines) if l.strip() == "0 0 0 0 0 0 0" and "STRUC" in vesta_lines[:i])
            dummy_struc = f" {dummy_site_id}  X  X1  1.0000  0.500000  0.500000  1.100000  1a  1\n                            0.000000   0.000000   0.000000  0.00\n"
            vesta_lines.insert(struc_end_idx, dummy_struc)
            
            # 在 ATOMT 注入隐身材质 (半径为0)
            atomt_end_idx = next(i for i, l in enumerate(vesta_lines) if l.strip() == "0 0 0 0 0 0" and "ATOMT" in vesta_lines[:i])
            dummy_atomt = " 99         X  0.0000 255 255 255 255 255 255 0\n"
            vesta_lines.insert(atomt_end_idx, dummy_atomt)
            
            # 注入蓝色大箭头 (RGB 0 100 255)
            vect_lines.append(f" {dummy_site_id}  {pu:.6f}  {pv:.6f}  {pw:.6f}  0\n")
            vectr_lines.append(f" {dummy_site_id}  {dummy_site_id}  0.35  0 100 255  1\n")
            print("=> 已在晶胞上方注入全局极化蓝色矢量。")
        except Exception as e:
            print(f"[-] 全局极化输入解析失败: {e}，跳过该步骤。")

    vect_lines.append(" 0 0 0 0 0\n")
    vectr_lines.append(" 0 0 0 0 0\n")

    # 4. 组装新 VESTA 文件 (覆盖或追加 VECT/VECTR)
    out_lines = []
    skip = False
    for line in vesta_lines:
        if line.strip() in ["VECT", "VECTR"]:
            skip = True
        if skip and line.strip() == "0 0 0 0 0":
            skip = False
            continue
        if not skip:
            out_lines.append(line)
            
    out_lines.extend(vect_lines)
    out_lines.extend(vectr_lines)
    
    out_name = vesta_file.replace('.vesta', '_polar.vesta')
    with open(out_name, 'w') as f:
        f.writelines(out_lines)
        
    print("="*70)
    print(f" [√] 大功告成！全新渲染文件已保存为: {out_name}")
    print("     请直接双击打开查看。如果有箭头反向或长度不适，随时可以重新运行调整。")