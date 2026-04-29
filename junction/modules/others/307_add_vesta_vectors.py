#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# ==========================================================
HELP = "[307] 极化位移与VESTA纯文本矢量组装"
# ==========================================================

import os
import sys
import numpy as np
import argparse

def setup_readline_completion():
    """
    配置 readline 以支持 input() 的 Tab 键文件路径自动补全。
    """
    try:
        import readline
        import glob
        
        def path_completer(text, state):
            # 获取匹配的文件列表
            options = glob.glob(text + '*')
            if state < len(options):
                return options[state]
            else:
                return None

        readline.set_completer(path_completer)
        # 绑定 Tab 键触发补全
        if 'libedit' in readline.__doc__:
            # 兼容 macOS 的 libedit
            readline.parse_and_bind("bind ^I rl_complete")
        else:
            # 兼容 Linux 的 GNU readline
            readline.parse_and_bind("tab: complete")
    except ImportError:
        # 如果在某些没有 readline 的 Windows 环境中，则静默忽略
        pass

def read_vasp_structure(filename):
    """
    读取VASP结构文件 (POSCAR/CONTCAR等)。
    支持 Direct 和 Cartesian 格式，支持 Selective dynamics 标签。
    返回: 晶格矩阵(3x3), 元素种类列表, 每种元素原子数列表, 分数坐标矩阵(Nx3)
    """
    with open(filename, 'r') as f:
        lines = f.readlines()
    
    # 提取缩放系数和晶格矢量
    scale = float(lines[1].strip())
    lattice = np.array([[float(x) for x in l.split()[:3]] for l in lines[2:5]]) * scale
    
    # 提取元素种类和数量
    species = lines[5].split()
    counts = [int(x) for x in lines[6].split()]
    total_atoms = sum(counts)
    
    # 判断是否存在 Selective dynamics
    start_line = 7
    if lines[7].strip().lower().startswith('s'):
        start_line = 8
        
    # 判断坐标类型 (Direct 还是 Cartesian)
    is_direct = lines[start_line].strip().lower().startswith('d')
    coord_data_start = start_line + 1
    
    # 提取坐标
    all_coords = []
    for i in range(total_atoms):
        # 仅截取前三个数值（忽略可能存在的 T T T）
        coords = [float(x) for x in lines[coord_data_start + i].split()[:3]]
        all_coords.append(coords)
    
    coords_np = np.array(all_coords)
    
    # 如果是笛卡尔坐标，转换为分数坐标
    if not is_direct:
        inv_lat = np.linalg.inv(lattice)
        coords_np = np.dot(coords_np, inv_lat)
        
    # 将分数坐标严格限制在 [0, 1) 区间内
    coords_np = coords_np % 1.0
        
    return lattice, species, counts, coords_np

def run(args):
    """
    Junction CLI 统一入口函数
    """
    print("="*98)
    print(" Junction 307: 原子位移计算与 VESTA 原生矢量文本生成 (安全文本注入版)")
    print("="*98)

    # 激活 Tab 键文件路径补全
    setup_readline_completion()

    # 1. 动态输入文件名 (此时可以使用 Tab 键补全当前目录下的文件)
    print("[提示] 直接按回车键将使用默认文件名，或输入文件名(支持Tab补全)")
    nonpolar_file = input("请输入顺电相(参考相)文件名 [POSCAR_nonpolar]: ").strip() or "POSCAR_nonpolar"
    polar_file = input("请输入铁电相(畸变相)文件名 [POSCAR_polar]: ").strip() or "POSCAR_polar"

    # 自检输入文件
    if not (os.path.exists(nonpolar_file) and os.path.exists(polar_file)):
        print(f"\n[错误] 找不到指定的文件: '{nonpolar_file}' 或 '{polar_file}'，请检查当前目录。")
        sys.exit(1)

    print(f"\n=> 正在解析结构文件: {nonpolar_file} & {polar_file} ...")
    lat_np, spec_np, count_np, coord_np = read_vasp_structure(nonpolar_file)
    lat_p, spec_p, count_p, coord_p = read_vasp_structure(polar_file)
    
    # 清洗元素名称 (兼容带有 _sv, _d 的赝势命名)
    spec_clean = [s.split('_')[0].split('/')[0] for s in spec_np]
    
    # 校验原子总数是否一致
    if sum(count_np) != sum(count_p):
        print("\n[错误] 两相的原子总数不一致！请确保结构严格对应。")
        sys.exit(1)

    # 展开原子名称列表 (例如: ['Ce', 'Ce', 'Ce', 'Ce', 'Ta', 'Ta'...])
    full_elements = []
    for elem, cnt in zip(spec_clean, count_np):
        full_elements.extend([elem] * cnt)

    total_atoms = len(full_elements)

    # 2. 核心计算：分数坐标差值与 PBC 安全锁
    # 计算位移：铁电相 - 顺电相
    diff_frac = coord_p - coord_np
    
    # PBC 取余逻辑：强制将位移限制在 [-0.5, 0.5] 区间
    # 这能完美解决微小位移导致分数坐标从 0.01 跳到 0.99 产生的假长线问题
    diff_frac = diff_frac - np.round(diff_frac)

    # 转换为笛卡尔坐标系的真实位移矢量 (基于顺电相晶格基准)
    disp_cart = np.dot(diff_frac, lat_np)

    # 3. 终端表格打印 (复刻截图排版)
    print("\n" + "="*98)
    print(" 数据模式：绝对位移 （未扣除任何参考系）")
    print("="*98)
    print(f"{'Atom':<7} | {'Elem':<6} | {'|d| (Å)':<11} | {'dx (Å)':<14} | {'dy (Å)':<14} | {'dz (Å)':<14}")
    print("-" * 98)

    abs_displacements = []
    for i in range(total_atoms):
        dx, dy, dz = disp_cart[i]
        norm = np.linalg.norm(disp_cart[i])
        abs_displacements.append(norm)
        elem = full_elements[i]
        
        # 格式化输出：复刻截图中的缩进与对齐
        print(f"Atom {i+1:<2} | {elem:<6} | {norm:9.5f}   | {dx:+12.5f}   | {dy:+12.5f}   | {dz:+12.5f}")

    print("="*98)

    # 4. 交互式阈值过滤
    print("\n[交互]")
    threshold_input = input("请根据上方数据输入位移过滤阈值 (单位: Å, 低于此值的矢量将被剔除)\n直接回车则默认设为 0.0: ").strip()
    
    try:
        threshold = float(threshold_input) if threshold_input else 0.0
    except ValueError:
        print("[警告] 输入无效，默认阈值设为 0.0")
        threshold = 0.0

    print(f"\n=> 已应用阈值: |d| < {threshold} Å 的原子将不生成位移箭头")

    # 筛选出有效位移的原子并准备 VESTA 文本块数据
    valid_vectors = []
    vec_idx = 1
    for i in range(total_atoms):
        if abs_displacements[i] >= threshold:
            dx, dy, dz = disp_cart[i]
            valid_vectors.append({
                'vec_idx': vec_idx,
                'atom_idx': i + 1,  # VESTA 原子序号从 1 开始
                'dx': dx,
                'dy': dy,
                'dz': dz
            })
            vec_idx += 1
            
    if not valid_vectors:
        print("=> [提示] 没有原子的位移大于设定阈值，未生成矢量文本。")
        sys.exit(0)
    else:
        print(f"=> 共有 {len(valid_vectors)} 个原子提取了有效位移矢量。")

    # 5. 格式化输出 VESTA 挂载文本块
    output_filename = "vectors_for_vesta.txt"
    
    with open(output_filename, 'w') as f:
        # --- 写入 VECTr 模块 (定义矢量的笛卡尔分量) ---
        f.write("VECTr\n")
        for v in valid_vectors:
            f.write(f"  {v['vec_idx']}    {v['dx']:10.5f}  {v['dy']:10.5f}  {v['dz']:10.5f}   0\n")
        f.write("  0 0 0 0 0\n")  # VESTA 模块结束标识符
        
        # --- 写入 VECTt 模块 (将矢量绑定到具体原子，设置粗细和颜色) ---
        f.write("VECTt\n")
        for v in valid_vectors:
            # 格式: 矢量绑定的ID, 原子真实序号, 调用的矢量编号, 箭头半径(预设0.2), R G B(预设红色 255 0 0), 是否激活(1)
            f.write(f"  {v['vec_idx']}  {v['atom_idx']}  {v['vec_idx']}  0.200  255 0 0 1\n")
        f.write("  0 0 0 0 0\n")  # VESTA 模块结束标识符

    print(f"\n[成功] 矢量文本块已生成: {output_filename}")
    print("\n--- 最后一步：如何将其应用到 VESTA ---")
    print("1. 用 VESTA 打开 POSCAR_nonpolar，点击 File -> Save as... 存为一个 .vesta 文件 (如 CeTaN3.vesta)。")
    print("2. 用 VS Code (或记事本) 打开刚刚保存的 .vesta 文件，滚动到最底部。")
    print("3. 打开本脚本生成的 vectors_for_vesta.txt，全选复制。")
    print("4. 在 .vesta 文件最底部，找到行数倒数的位置（不要破坏原有文本），将复制的内容直接粘贴进去并保存。")
    print("5. 回到 VESTA 重新加载修改后的 .vesta 文件，箭头即可100%完美显现！")

# 供单独测试使用
if __name__ == "__main__":
    run(argparse.Namespace())