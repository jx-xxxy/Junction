import os
import shutil
import numpy as np
import re  # Phase 2 提取 OUTCAR 必备

HELP = "[201] 铁电极化Berry Phase计算自动化 (插值与后处理)"

def read_poscar_strict(filename):
    """
    严谨解析 POSCAR 文件，分离文件头、晶格矢量、坐标与选择性动力学标记
    """
    if not os.path.exists(filename):
        return None

    with open(filename, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    scale = float(lines[1].strip())
    lattice = []
    for i in range(2, 5):
        lattice.append([float(x) for x in lines[i].split()])
    lattice_matrix = np.array(lattice) * scale
    
    # 严格判断 VASP 5 (第6行是元素) 还是 VASP 4 (第6行是原子数)
    try:
        counts = [int(x) for x in lines[5].split()]
        counts_line_idx = 5
    except ValueError:
        counts = [int(x) for x in lines[6].split()]
        counts_line_idx = 6
        
    total_atoms = sum(counts)
    
    # 顺延解析选择性动力学与坐标系标识
    current_idx = counts_line_idx + 1
    line = lines[current_idx].strip().lower()
    
    is_seldyn = False
    if line.startswith('s'):
        is_seldyn = True
        current_idx += 1
        line = lines[current_idx].strip().lower()
        
    is_direct = True
    if line.startswith('c') or line.startswith('k'):
        is_direct = False
        
    coord_start = current_idx + 1
    
    coords = []
    flags = []
    for i in range(coord_start, coord_start + total_atoms):
        parts = lines[i].split()
        coords.append([float(x) for x in parts[:3]])
        if len(parts) >= 6:
            flags.append("  ".join(parts[3:6]))
        else:
            flags.append("")
            
    return {
        'head_lines': lines[:coord_start],
        'lattice': lattice_matrix,
        'coords': np.array(coords),
        'flags': flags,
        'total_atoms': total_atoms,
        'is_direct': is_direct
    }

def check_incar_warnings():
    """
    只读不改：扫描 INCAR 并输出醒目警告
    """
    if not os.path.exists("INCAR"):
        return
        
    with open("INCAR", 'r', encoding='utf-8') as f:
        content = f.read().upper()
        
    print("\n" + "!"*60)
    print(" [INCAR 极化参数校验预警 (脚本严格未修改您的文件)]")
    if "LCALCPOL" not in content or "LCALCPOL=.TRUE." not in content.replace(" ", ""):
        print("  ⚠️ 警告: INCAR 中似乎未正确开启 LCALCPOL = .TRUE.")
    else:
        print("  ✅ LCALCPOL 状态: 已检测到开启")
        
    if "NCORE" in content:
        print("  🛑 严重警告: VASP 极化计算不支持 NCORE！")
        print("     请务必手动注释或删除 INCAR 中的 NCORE 参数，否则任务必将报错终止！")
    print("!"*60 + "\n")

def prep_polarization():
    print("\n" + "-"*40)
    print(" [阶段一] 生成极化插值结构与任务部署")
    print("-" * 40)
    
    # 1. 检查基础文件
    req_files = ['POSCAR_polar', 'POSCAR_nonpolar', 'INCAR', 'POTCAR', 'KPOINTS', 'sub.vasp']
    missing = [f for f in req_files if not os.path.exists(f)]
    if missing:
        print(f"[-] 错误：缺少必需文件 -> {', '.join(missing)}")
        return

    # 2. 读取结构
    nonpolar = read_poscar_strict("POSCAR_nonpolar")
    polar = read_poscar_strict("POSCAR_polar")
    
    if not nonpolar['is_direct'] or not polar['is_direct']:
        print("[-] 错误：极化计算的坐标插值必须基于 Direct (分数坐标)！请转换后重试。")
        return
        
    if nonpolar['total_atoms'] != polar['total_atoms']:
        print(f"[-] 致命错误：原子数不匹配！非极性相({nonpolar['total_atoms']}) vs 极性相({polar['total_atoms']})")
        return

    # 3. 核心插值算法 (引入最小镜像约定)
    num_points = input("[*] 请输入插值步数 (包含始末，默认 5 步): ").strip()
    num_points = int(num_points) if num_points.isdigit() else 5
    
    pos1 = nonpolar['coords']
    pos2 = polar['coords']
    
    # 计算分数坐标差值，并映射到 [-0.5, 0.5] 区间 (处理周期性边界穿越)
    delta_frac = pos2 - pos1
    delta_frac = delta_frac - np.round(delta_frac)
    
    # 将分数位移转换为真实笛卡尔位移，并检查最大位移量
    delta_cart = np.dot(delta_frac, nonpolar['lattice'])
    distances = np.linalg.norm(delta_cart, axis=1)
    max_disp = np.max(distances)
    
    print(f"\n[*] 结构校验完毕. 原子最大位移: {max_disp:.4f} Å")
    if max_disp > 0.8:
        print("  ⚠️ [警告] 最大位移超过了 0.8 Å！")
        print("  请确认两个 POSCAR 中的原子序号是否严格对应，或者结构是否发生化学键断裂！")
        print("  (脚本将继续执行，请自行决定是否提交)")

    # 4. 执行警告审查 (绝不修改 INCAR)
    check_incar_warnings()
    
    # 5. 生成文件夹与部署
    generated_dirs = []
    print("[*] 开始生成插值目录结构...")
    for i in range(num_points):
        ratio = i / (num_points - 1)
        # 插值并利用 mod 1.0 重新折叠回 [0, 1) 的基本原胞内
        new_coords = pos1 + delta_frac * ratio
        new_coords = np.mod(new_coords, 1.0)
        
        dir_name = str(i)
        generated_dirs.append(dir_name)
        os.makedirs(dir_name, exist_ok=True)
        
        # 写入 POSCAR
        pos_path = os.path.join(dir_name, "POSCAR")
        with open(pos_path, 'w', newline='\n') as f:
            for line in nonpolar['head_lines']:
                f.write(line)
            for j in range(nonpolar['total_atoms']):
                coord_str = f"  {new_coords[j,0]:15.10f}  {new_coords[j,1]:15.10f}  {new_coords[j,2]:15.10f}"
                flag_str = f"  {nonpolar['flags'][j]}" if nonpolar['flags'][j] else ""
                f.write(coord_str + flag_str + "\n")
            
        # 复制其他运行所需文件 (保证各文件夹独立完整)，将 sub.vasp 直接发配到各文件夹
        for f in ['INCAR', 'POTCAR', 'KPOINTS', 'sub.vasp']:
            shutil.copy(f, os.path.join(dir_name, f))
        
    print(f"  [+] 成功生成 {num_points} 个状态目录 ({' '.join(generated_dirs)})")

    print("\n[*] ===========================================")
    print("[*] 极化任务准备完毕！")
    print("[*] 每个计算目录下均已为您放入了独立的 sub.vasp")
    print("[*] 若想一次性并发提交所有任务，请直接复制并执行以下单行命令：")
    print(f"    for d in {' '.join(generated_dirs)}; do cd $d && sbatch sub.vasp && cd ..; done")
    print("[*] 等待全部算完后，再次运行 junction 201 进入阶段二处理数据。")
    print("[*] ===========================================\n")

def post_polarization():
    print("\n" + "-"*40)
    print(" [阶段二] 数据提取与极化分支校正")
    print("-" * 40)
    
    # 交互式设定计算的物理路径
    print("\n[*] 极化演化路径类型确认:")
    print("  [1] 顺电相 (PE) -> 铁电相 (FE)   (默认, 自发极化 Ps = ΔP)")
    print("  [2] 极化反转 (-FE) -> 极化反转 (+FE) (自发极化 Ps = ΔP / 2)")
    path_type = input("请选择路径类型 (1 或 2，直接回车默认 1): ").strip()
    is_reversal = (path_type == '2')
    
    # 交互式设定材料维度与方向
    dim_str = input("\n[*] 请输入材料维度 (2 或 3，直接回车默认 3): ").strip()
    dim = 2 if dim_str == '2' else 3
    
    dir_str = input("[*] 请输入提取极化的方向 (x/y/z，直接回车默认 z): ").strip().lower()
    if dir_str not in ['x', 'y', 'z']:
        dir_str = 'z'
    dir_idx = {'x': 0, 'y': 1, 'z': 2}[dir_str]
    
    # 尝试从 0/POSCAR 中获取晶格以计算极化量子和体积/面积
    if not os.path.exists("0/POSCAR") or not os.path.exists("0/OUTCAR"):
        print("[-] 错误: 找不到 0/POSCAR 或 0/OUTCAR。请确保在插值路径的根目录下执行。")
        return
        
    struct = read_poscar_strict("0/POSCAR")
    lat = struct['lattice']
    
    # 极化量子 P_q = 1.0 * 方向晶格长度
    L_dir = np.linalg.norm(lat[dir_idx])
    P_q = 1.0 * L_dir
    
    print(f"\n[+] 结构参数提取成功:")
    print(f"    - 提取方向: {dir_str.upper()}")
    print(f"    - 极化量子 P_q = {P_q:.4f} |e|·Å")
    
    # 计算换算因子 (核心修复：二维面积计算)
    if dim == 3:
        vol = np.abs(np.dot(lat[0], np.cross(lat[1], lat[2])))
        factor = 1602.176 / vol
        unit = "μC/cm²"
        print(f"    - 晶胞体积 V = {vol:.4f} Å³")
    else:
        # 二维材料：严格取面内基矢构成的面积（假定面内位于 XY 平面，对应 lat[0] 和 lat[1]）
        area = np.linalg.norm(np.cross(lat[0], lat[1]))
        factor = 16.02176 / area
        unit = "10^-10 C/m" # 此单位等同于 100 pC/m
        print(f"    - 平面面积 S = {area:.4f} Å²")

    print("\n[*] 正在解析各 OUTCAR 并进行分支跳跃校正...")
    
    P_ion_list = []
    P_elc_list = []
    P_raw_list = []
    folders = []
    
    # 自动遍历 0, 1, 2...
    i = 0
    while os.path.exists(f"{i}/OUTCAR"):
        with open(f"{i}/OUTCAR", "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
            
        # 兼容 VASP 文本中的 'electrons Angst' 与 '|e| Angst'
        elc_matches = re.findall(r"p\[elc\]=\(\s*([\d\.E\+-]+)\s+([\d\.E\+-]+)\s+([\d\.E\+-]+)\s*\)\s*(?:electrons|\|e\|)\s*Angst", content, re.IGNORECASE)
        ion_matches = re.findall(r"p\[ion\]=\(\s*([\d\.E\+-]+)\s+([\d\.E\+-]+)\s+([\d\.E\+-]+)\s*\)\s*(?:electrons|\|e\|)\s*Angst", content, re.IGNORECASE)
        
        if not elc_matches or not ion_matches:
            print(f"[-] 错误: 在 {i}/OUTCAR 中未找到极化偶极矩 (Berry phase 可能未收敛或无参数)！")
            return
            
        # 取最后一次输出的电子和离子偶极矩
        elc_dipole = [float(x) for x in elc_matches[-1]]
        ion_dipole = [float(x) for x in ion_matches[-1]]
        
        P_elc = elc_dipole[dir_idx]
        P_ion = ion_dipole[dir_idx]
        P_raw = P_elc + P_ion
        
        P_elc_list.append(P_elc)
        P_ion_list.append(P_ion)
        P_raw_list.append(P_raw)
        folders.append(i)
        i += 1
        
    if not P_raw_list:
        print("[-] 未提取到任何有效数据，退出。")
        return
        
    # --- 核心：跳跃校正 (Branch Tracking) ---
    P_corrected = [P_raw_list[0]]
    current_shift = 0
    
    print("-" * 50)
    for i in range(1, len(P_raw_list)):
        # 相比上一步修正后值的偏差
        delta = (P_raw_list[i] + current_shift * P_q) - P_corrected[i-1]
        step_shift = 0
        
        while delta > P_q / 2.0:
            delta -= P_q
            step_shift -= 1
            current_shift -= 1
        while delta < -P_q / 2.0:
            delta += P_q
            step_shift += 1
            current_shift += 1
            
        P_corrected.append(P_raw_list[i] + current_shift * P_q)
        
        # 如果发生校正，主动告知用户
        if step_shift != 0:
            print(f"  ⚠️ [跳跃校正] 状态 {i-1} -> {i}: 修正了 {step_shift} 个极化量子")
            
    print("  [✓] 路径扫描完成，曲线已平滑！")
    print("-" * 50)
    
    # 换算至物理单位
    P_final = [P * factor for P in P_corrected]
    P_ion_final = [P * factor for P in P_ion_list]
    
    # 打印最终详细报告 (按要求：总极化修正后，电子项直接由 总极化 - 离子极化 得到)
    print(f"\n[+] 最终极化演化结果 (换算后单位: {unit})")
    print(f"  {'状态(Image)':<11} | {'离子极化 P_ion':<16} | {'电子极化 P_elc':<16} | {'总极化 P_total':<16}")
    print("-" * 75)
    for i in range(len(folders)):
        P_elc_final = P_final[i] - P_ion_final[i]
        print(f"  {folders[i]:<11} | {P_ion_final[i]:<16.4f} | {P_elc_final:<16.4f} | {P_final[i]:<16.4f}")
    print("-" * 75)
    
    # 计算极化差并判定自发极化大小
    delta_P = P_final[-1] - P_final[0]
    delta_P_ion = P_ion_final[-1] - P_ion_final[0]
    delta_P_elc = delta_P - delta_P_ion
    
    print(f"\n[*] 极化分量贡献解析:")
    print(f"    - 离子位移贡献 ΔP_ion = {delta_P_ion:.4f} {unit}")
    print(f"    - 电子云变形贡献 ΔP_elc = {delta_P_elc:.4f} {unit}")
    print(f"    - 极化总变化量 ΔP = {delta_P:.4f} {unit}")
    
    if is_reversal:
        print(f"\n[*] 翻转路径: 等效自发极化矢量分量 Ps = ΔP / 2 = {delta_P/2.0:.4f} {unit}")
    else:
        print(f"\n[*] 顺电->铁电: 自发极化矢量分量 Ps = ΔP = {delta_P:.4f} {unit}")

def run(args=None):
    print("="*60)
    print(" [201] 铁电极化 (Berry Phase) 自动化计算模块")
    print("="*60)
    
    print("  [1] 阶段一: 准备极化插值结构与提交任务 (Prep)")
    print("  [2] 阶段二: 提取数据与校正极化多值性 (Post)")
    print("  [0] 退出")
    
    choice = input("\n请选择执行的操作: ").strip()
    
    if choice == '1':
        prep_polarization()
    elif choice == '2':
        post_polarization()
    elif choice == '0':
        print("退出。")
    else:
        print("[-] 无效选择。")

if __name__ == "__main__":
    run()