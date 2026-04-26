#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# ==========================================================
HELP = "[202] 点电荷模型极化计算 (PCM) - 兼容缺陷补偿与动态输入"
# ==========================================================

import os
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
    print("="*70)
    print(" Junction 202: 相对位移极化计算 (点电荷模型 PCM) - 兼容缺陷与2D/3D")
    print("="*70)

    # 激活 Tab 键文件路径补全
    setup_readline_completion()

    # 1. 动态输入文件名 (此时可以使用 Tab 键补全当前目录下的文件)
    print("[提示] 直接按回车键将使用默认文件名 (POSCAR/CONTCAR)，或输入文件名(支持Tab补全)")
    ref_file = input("请输入无缺陷参考相的文件名 [POSCAR]: ").strip() or "POSCAR"
    dist_file = input("请输入畸变/缺陷相的文件名 [CONTCAR]: ").strip() or "CONTCAR"

    # 自检输入文件
    if not (os.path.exists(ref_file) and os.path.exists(dist_file)):
        print(f"\n[错误] 找不到指定的文件: '{ref_file}' 或 '{dist_file}'，请检查当前目录。")
        return

    print(f"\n=> 正在解析结构文件: {ref_file} & {dist_file} ...")
    lat_ref, spec_ref, count_ref, coord_ref = read_vasp_structure(ref_file)
    lat_dist, spec_dist, count_dist, coord_dist = read_vasp_structure(dist_file)
    
    # --- 修复 1：清洗元素名称，去掉 _d/xxx 等伪势尾巴，防止误判为空位 ---
    spec_ref = [s.split('_')[0].split('/')[0] for s in spec_ref]
    spec_dist = [s.split('_')[0].split('/')[0] for s in spec_dist]
    
    # --- 修复 2：加入 2D/3D 极化维度选择 ---
    print("\n=> 请选择极化计算维度:")
    print("  [1] 3D 体极化 (单位: μC/cm²)")
    print("  [2] 2D 面内极化 (单位: 10⁻¹⁰ C/m)")
    dim_choice = input("请输入序号 [1/2, 默认 1]: ").strip() or "1"

    if dim_choice == '2':
        divisor = np.linalg.norm(np.cross(lat_dist[0], lat_dist[1]))
        CONV_FACTOR = 16.02176634
        unit_str = "10⁻¹⁰ C/m"
        print(f"=> 畸变相晶胞基平面面积: {divisor:.4f} Å²\n")
    else:
        divisor = np.abs(np.linalg.det(lat_dist))
        CONV_FACTOR = 1602.176634
        unit_str = "μC/cm²"
        print(f"=> 畸变相晶胞体积: {divisor:.4f} Å³\n")

    # 存储所有原子的计算信息: (元素名, 电荷量Z, 分数坐标位移ds)
    full_atom_list = [] 
    
    ref_idx = 0
    dist_idx = 0
    
    print("-" * 70)
    print(" 步骤 1: 匹配原子体系与电荷分配")
    print("-" * 70)
    
    # 这里的匹配逻辑完全保留你的原始代码
    for i, element in enumerate(spec_ref):
        n_ref = count_ref[i]
        # 处理 CONTCAR 中缺少某种元素的情况
        n_dist = count_dist[spec_dist.index(element)] if element in spec_dist else 0
        n_vac = n_ref - n_dist
        
        # 询问名义电荷
        while True:
            try:
                charge = float(input(f"[输入] 请输入 {element} 元素的正常名义电荷 (例如 3, 4, -2): "))
                break
            except ValueError:
                print("  无效输入，请输入数字。")
        
        # 存在缺陷的情况
        if n_vac > 0:
            print(f"  [!] 检测到 {element} 元素缺失了 {n_vac} 个原子 (发生空位)。")
            while True:
                try:
                    comp_charge = float(input(f"[输入] 请输入 {element} 空位处的补偿电荷 (建议输入 {-charge} 以保持电中性): "))
                    break
                except ValueError:
                    print("  无效输入，请输入数字。")
            
            # 提取参考相和畸变相中该元素的坐标子集
            subset_ref = coord_ref[ref_idx : ref_idx + n_ref]
            subset_dist = coord_dist[dist_idx : dist_idx + n_dist]
            
            matched_dist_indices = set()
            
            # 对参考相的每个原子，去畸变相里找匹配点
            for r_i, r_coord in enumerate(subset_ref):
                found = False
                for d_i, d_coord in enumerate(subset_dist):
                    if d_i in matched_dist_indices: 
                        continue
                        
                    # 计算两点分数坐标差，并执行周期性边界折叠
                    diff = r_coord - d_coord
                    diff = diff - np.round(diff) 
                    
                    # 转换到实际物理空间看距离
                    dist_cart = np.linalg.norm(np.dot(diff, lat_ref))
                    
                    # 匹配阈值定为 2.0 Å (足以容纳正常的声子畸变或铁电位移)
                    if dist_cart < 2.0:
                        # 找到匹配原子，计算真实的位移 ds (畸变 - 参考)
                        ds = d_coord - r_coord
                        ds = ds - np.round(ds) # 核心防跳变逻辑
                        full_atom_list.append((element, charge, ds))
                        matched_dist_indices.add(d_i)
                        found = True
                        break
                        
                if not found:
                    # 在 2.0 Å 内没找到，确认为空位
                    # 虚原子的位移为 0 (钉在理想晶格位)，贡献配平电荷
                    print(f"  -> 已在分数坐标 [{r_coord[0]:.3f}, {r_coord[1]:.3f}, {r_coord[2]:.3f}] 处部署补偿电荷点。")
                    full_atom_list.append((f"{element}_vac", comp_charge, np.array([0.0, 0.0, 0.0])))

            ref_idx += n_ref
            dist_idx += n_dist
            
        # 正常一一对应的情况 (无缺陷)
        else:
            for j in range(n_ref):
                r_c = coord_ref[ref_idx + j]
                d_c = coord_dist[dist_idx + j]
                
                # 计算分数坐标差并严格折叠
                ds = d_c - r_c
                ds = ds - np.round(ds)
                full_atom_list.append((element, charge, ds))
                
            ref_idx += n_ref
            dist_idx += n_dist

    # 检查总电荷是否守恒 (电中性验证)
    total_system_charge = sum([item[1] for item in full_atom_list])
    print(f"\n=> 体系总名义电荷核算: {total_system_charge:.4f}")
    if abs(total_system_charge) > 1e-4:
        print("[警告] 体系当前未保持电中性！极化结果可能会受到原点选取的影响。请检查您的名义电荷/补偿电荷输入。")

    print("\n" + "-" * 70)
    print(" 步骤 2: 计算偶极矩与宏观极化")
    print("-" * 70)

    total_dipole_cart = np.zeros(3)
    
    for atom_data in full_atom_list:
        name, q, ds = atom_data
        # 将分数坐标位移转换回实际位移 (相对于畸变晶格)
        dr_cart = np.dot(ds, lat_dist)
        total_dipole_cart += q * dr_cart

    # 计算极化强度 (使用选择好的 divisor 和 CONV_FACTOR)
    polarization = (total_dipole_cart / divisor) * CONV_FACTOR

    print(f"晶胞总偶极矩 (e·Å):")
    print(f"  μ_x = {total_dipole_cart[0]:12.6f}")
    print(f"  μ_y = {total_dipole_cart[1]:12.6f}")
    print(f"  μ_z = {total_dipole_cart[2]:12.6f}")
    
    print(f"\n宏观极化强度 P ({unit_str}):")
    print(f"  Px = {polarization[0]:12.6f}")
    print(f"  Py = {polarization[1]:12.6f}")
    print(f"  Pz = {polarization[2]:12.6f}")
    print("="*70)
    
    # 修复结尾输出名字笔误，统一使用 202
    output_filename = 'polarization_pcm_202.txt'
    with open(output_filename, 'w') as f:
        f.write("Point Charge Model (PCM) Polarization - Junction 202\n")
        f.write("----------------------------------------------------\n")
        f.write(f"Px ({unit_str}) = {polarization[0]:.6f}\n")
        f.write(f"Py ({unit_str}) = {polarization[1]:.6f}\n")
        f.write(f"Pz ({unit_str}) = {polarization[2]:.6f}\n")
        
    print(f"=> 计算完成。结果已保存至 {output_filename}")

# 如果需要单独运行此脚本，也可以直接触发 run
if __name__ == "__main__":
    run(argparse.Namespace())