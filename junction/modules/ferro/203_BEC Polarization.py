#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# ==========================================================
HELP = "[203] 波恩有效电荷极化计算 (BEC)"
# ==========================================================

import os
import numpy as np
import argparse
import glob

def setup_readline_completion():
    """配置 readline 以支持 input() 的 Tab 键文件路径自动补全。"""
    try:
        import readline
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

def fuzzy_find_outcar(user_input):
    """
    模糊匹配寻找 OUTCAR 文件。
    1. 若是精确文件，直接返回。
    2. 若是目录，在目录下找 OUTCAR。
    3. 若两者都不是，在当前目录进行字符串模糊搜索 (如包含 user_input 且忽略大小写)。
    """
    if os.path.isfile(user_input):
        return user_input
    
    if os.path.isdir(user_input):
        possible_path = os.path.join(user_input, "OUTCAR")
        if os.path.isfile(possible_path):
            return possible_path
            
    # 模糊搜索当前目录
    user_input_lower = user_input.lower()
    for file in os.listdir('.'):
        if os.path.isfile(file) and user_input_lower in file.lower():
            return file
            
    return None

def extract_born_tensors(outcar_path, output_path="BORN_TENSORS.txt"):
    """从 OUTCAR 中提取 Born Effective Charge 张量，并保存为易读格式。"""
    print(f"\n=> 正在从 {outcar_path} 提取波恩有效电荷张量...")
    
    with open(outcar_path, 'r') as f:
        lines = f.readlines()
        
    born_start_idx = -1
    # 倒序查找，确保拿到的是 OUTCAR 最后一次计算的张量
    for i in range(len(lines)-1, -1, -1):
        if "BORN EFFECTIVE CHARGES" in lines[i]:
            born_start_idx = i
            break
            
    if born_start_idx == -1:
        print("[错误] 未能在 OUTCAR 中找到 'BORN EFFECTIVE CHARGES' 标签。请确保执行了 LEPSILON = .TRUE. 计算。")
        return False
        
    # 解析张量
    tensors = []
    i = born_start_idx + 2
    atom_count = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("ion"):
            atom_count += 1
            matrix = []
            # 提取后续的 3 行作为 3x3 矩阵
            for j in range(1, 4):
                parts = lines[i+j].split()
                # VASP 格式: 1    Zxx  Zxy  Zxz
                matrix.append([float(parts[1]), float(parts[2]), float(parts[3])])
            tensors.append(np.array(matrix))
            i += 4
        elif "------" in line and atom_count > 0:
            # 读取结束标记
            break
        else:
            i += 1
            
    if not tensors:
        print("[错误] 找到了标签，但未能成功解析任何原子张量。")
        return False
        
    print(f"=> 提取成功！共提取了 {len(tensors)} 个原子的 BEC 张量。")
    
    # 保存到文件 (带注释格式，方便用户手动修改)
    with open(output_path, 'w') as f:
        f.write("# BORN EFFECTIVE CHARGE TENSORS\n")
        f.write("# 格式: 3x3矩阵。支持以 '#' 开头的注释行\n\n")
        for idx, tensor in enumerate(tensors):
            f.write(f"# Atom {idx + 1}\n")
            for row in tensor:
                f.write(f"{row[0]:12.5f}  {row[1]:12.5f}  {row[2]:12.5f}\n")
            f.write("\n")
            
    print(f"=> 张量已保存至: {output_path}")
    print("=> 预览第一个原子的张量:")
    print(tensors[0])
    return True

def read_vasp_structure(filename):
    """读取VASP结构文件 (支持 Direct 和 Cartesian，自动转换为 Direct)"""
    with open(filename, 'r') as f:
        lines = f.readlines()
    
    scale = float(lines[1].strip())
    lattice = np.array([[float(x) for x in l.split()[:3]] for l in lines[2:5]]) * scale
    species = lines[5].split()
    counts = [int(x) for x in lines[6].split()]
    total_atoms = sum(counts)
    
    start_line = 7
    if lines[7].strip().lower().startswith('s'):
        start_line = 8
    is_direct = lines[start_line].strip().lower().startswith('d')
    coord_data_start = start_line + 1
    
    all_coords = []
    for i in range(total_atoms):
        coords = [float(x) for x in lines[coord_data_start + i].split()[:3]]
        all_coords.append(coords)
    coords_np = np.array(all_coords)
    
    if not is_direct:
        inv_lat = np.linalg.inv(lattice)
        coords_np = np.dot(coords_np, inv_lat)
        
    coords_np = coords_np % 1.0
    return lattice, species, counts, coords_np

def load_born_tensors(filename):
    """读取包含注释的张量文本文件"""
    tensors = []
    current_matrix = []
    with open(filename, 'r') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = [float(x) for x in line.split()]
            if len(parts) == 3:
                current_matrix.append(parts)
                if len(current_matrix) == 3:
                    tensors.append(np.array(current_matrix))
                    current_matrix = []
    return tensors

def calculate_bec_polarization():
    """执行波恩有效电荷的张量极化计算"""
    print("\n" + "-" * 70)
    print(" 模式 [2]: 极化强度计算")
    print("-" * 70)
    
    ref_file = input("请输入无缺陷参考相的文件名 (支持Tab补全) [POSCAR]: ").strip() or "POSCAR"
    dist_file = input("请输入畸变/铁电相的文件名 (支持Tab补全) [CONTCAR]: ").strip() or "CONTCAR"
    born_file = input("请输入张量数据的文件名 (支持Tab补全) [BORN_TENSORS.txt]: ").strip() or "BORN_TENSORS.txt"

    if not (os.path.exists(ref_file) and os.path.exists(dist_file) and os.path.exists(born_file)):
        print(f"\n[错误] 请检查文件是否存在: {ref_file}, {dist_file}, {born_file}")
        return

    print("\n=> 请选择极化计算维度:")
    print("  [1] 3D 体极化 (单位: μC/cm²)")
    print("  [2] 2D 面内极化 (单位: 10⁻¹⁰ C/m)")
    dim_choice = input("请输入序号 [1/2, 默认 1]: ").strip() or "1"

    print(f"\n=> 解析结构文件...")
    lat_ref, spec_ref, count_ref, coord_ref = read_vasp_structure(ref_file)
    lat_dist, spec_dist, count_dist, coord_dist = read_vasp_structure(dist_file)
    
    total_atoms_ref = sum(count_ref)
    total_atoms_dist = sum(count_dist)
    
    if total_atoms_ref != total_atoms_dist:
        print("[错误] BEC计算要求参考相和畸变相的原子必须一一对应，当前原子数不匹配！")
        return
        
    print(f"=> 读取张量文件: {born_file}")
    tensors = load_born_tensors(born_file)
    if len(tensors) != total_atoms_ref:
        print(f"[错误] 张量数量 ({len(tensors)}) 与原子数量 ({total_atoms_ref}) 不匹配！请检查文本文件。")
        return

    # 根据选择确定分母和单位换算常数
    if dim_choice == '2':
        # 2D面内极化: 计算面积 (基于晶格基矢 a 和 b 叉乘)
        area_dist = np.linalg.norm(np.cross(lat_dist[0], lat_dist[1]))
        divisor = area_dist
        conv_factor = 16.02176634
        unit_str = "10⁻¹⁰ C/m"
        print(f"=> 畸变相晶胞面积: {divisor:.4f} Å²")
    else:
        # 3D体极化: 计算体积
        vol_dist = np.abs(np.linalg.det(lat_dist))
        divisor = vol_dist
        conv_factor = 1602.176634
        unit_str = "μC/cm²"
        print(f"=> 畸变相晶胞体积: {divisor:.4f} Å³")

    # 极化计算主逻辑
    total_dipole_cart = np.zeros(3)

    for i in range(total_atoms_ref):
        r_c = coord_ref[i]
        d_c = coord_dist[i]
        
        # 1. 计算分数坐标位移并防量子跳变折叠
        ds = d_c - r_c
        ds = ds - np.round(ds)
        
        # 2. 映射为笛卡尔位移向量 (以参考晶格基矢为基准)
        dr_cart = np.dot(ds, lat_ref)
        
        # 3. 张量点乘 (3x3 矩阵 点乘 3x1 向量)
        Z_tensor = tensors[i]
        p_atom = np.dot(Z_tensor, dr_cart) 
        
        # 4. 累加各个原子的偶极矩贡献
        total_dipole_cart += p_atom

    polarization = (total_dipole_cart / divisor) * conv_factor

    # 准备输出和写入文件的统一文本
    result_text = (
        f"======================================================================\n"
        f" 计算完成 (波恩有效电荷 BEC 极化强度)\n"
        f"======================================================================\n"
        f"体系总极化差 ΔP ({unit_str}):\n"
        f"  ΔPx = {polarization[0]:12.6f}\n"
        f"  ΔPy = {polarization[1]:12.6f}\n"
        f"  ΔPz = {polarization[2]:12.6f}\n"
        f"======================================================================\n"
    )

    print("\n" + result_text.strip())
    
    # 结果完整写入文件，方便二次查看
    output_filename = 'polarization_bec_203.txt'
    with open(output_filename, 'w') as f:
        f.write("Born Effective Charge (BEC) Polarization - Junction 203\n")
        f.write("----------------------------------------------------\n")
        f.write(result_text)
        
    print(f"=> 结果已保存至 {output_filename}")

def run(args):
    """Junction CLI 统一入口函数"""
    setup_readline_completion()
    
    print("="*70)
    print(" Junction 203: 波恩有效电荷极化计算 (BEC) 工具箱")
    print("="*70)
    print("  [1] 提取模式: 从 OUTCAR 提取张量并保存为文本 (供测试/修改)")
    print("  [2] 计算模式: 读取结构和张量文本计算极化强度")
    print("  [0] 退出")
    print("-" * 70)
    
    while True:
        choice = input("请选择操作序号 [1/2/0]: ").strip()
        if choice in ['0', 'q', 'exit']:
            return
        elif choice == '1':
            user_outcar = input("\n请输入 OUTCAR 文件路径 (支持模糊匹配或Tab补全) [OUTCAR]: ").strip() or "OUTCAR"
            actual_outcar = fuzzy_find_outcar(user_outcar)
            if actual_outcar:
                print(f"  [匹配成功] 找到目标文件: {actual_outcar}")
                tensor_out = input("请输入保存张量的文件名 (支持Tab补全) [BORN_TENSORS.txt]: ").strip() or "BORN_TENSORS.txt"
                extract_born_tensors(actual_outcar, tensor_out)
            else:
                print(f"  [匹配失败] 无法在当前路径下找到包含 '{user_outcar}' 的文件。")
            break
        elif choice == '2':
            calculate_bec_polarization()
            break
        else:
            print("  无效的选择，请重新输入。")

if __name__ == "__main__":
    run(argparse.Namespace())