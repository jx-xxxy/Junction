import os
import shutil
import numpy as np

HELP = "[105] 铁电极化Berry Phase计算自动化 (插值与后处理)"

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
    
    coord_start = 0
    is_direct = True
    is_seldyn = False
    
    for i in range(5, len(lines)):
        line = lines[i].strip().lower()
        if line.startswith('s'):
            is_seldyn = True
        elif line.startswith('d'):
            is_direct = True
            coord_start = i + 1
            break
        elif line.startswith('c') or line.startswith('k'):
            is_direct = False
            coord_start = i + 1
            break
            
    # 解析原子总数
    counts_line_idx = coord_start - 3 if is_seldyn else coord_start - 2
    try:
        counts = [int(x) for x in lines[counts_line_idx].split()]
        total_atoms = sum(counts)
    except ValueError:
        # 兼容缺少元素符号行的老版 VASP 格式
        counts = [int(x) for x in lines[5].split()]
        total_atoms = sum(counts)
        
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

def extract_vasp_cmd():
    """提取提交脚本中的 VASP 执行命令"""
    if not os.path.exists("sub.sh"):
        return "mpirun vasp_std"
        
    with open('sub.sh', 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            stripped = line.strip()
            if not stripped.startswith('#') and any(k in stripped for k in ['vasp', 'srun', 'mpirun', 'mpiexec']):
                if 'module' not in stripped and 'export' not in stripped and 'source' not in stripped:
                    return stripped.split('>')[0].split('|')[0].strip()
    return "mpirun vasp_std"

def prep_polarization():
    print("\n" + "-"*40)
    print(" [阶段一] 生成极化插值结构与任务部署")
    print("-"*40)
    
    # 1. 检查基础文件
    req_files = ['POSCAR_polar', 'POSCAR_nonpolar', 'INCAR', 'POTCAR', 'KPOINTS', 'sub.sh']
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
                
        # 复制其他运行所需文件 (保证各文件夹独立完整)
        for f in ['INCAR', 'POTCAR', 'KPOINTS']:
            shutil.copy(f, os.path.join(dir_name, f))
            
    print(f"  [+] 成功生成 {num_points} 个状态目录 ({' '.join(generated_dirs)})")

    # 6. 生成一键串行提交流程 (防雪崩版本)
    with open('sub.sh', 'r', encoding='utf-8', errors='ignore') as f:
        sub_template_lines = [line for line in f.readlines() if not any(k in line.strip() for k in ['vasp', 'srun', 'mpirun', 'mpiexec'])]
        
    vasp_cmd = extract_vasp_cmd()
    
    with open("run_polar_all.sh", 'w', newline='\n') as f:
        for line in sub_template_lines:
            f.write(line)
        f.write("\n")
        f.write(f"DIRS=\"{' '.join(generated_dirs)}\"\n\n")
        f.write("for dir in $DIRS; do\n")
        f.write("    echo \"=========================================\"\n")
        f.write("    echo \"==> Running Polarization Point: $dir\"\n")
        f.write("    cd \"./$dir\" || { echo \"[FATAL ERROR] 无法进入 $dir 目录！\"; exit 1; }\n\n")
        f.write(f"    {vasp_cmd} > log.pi 2>&1\n\n")
        f.write("    cd .. || exit 1\n")
        f.write("done\n")
        f.write("echo \"[✅] 所有极化插值点计算完毕。\"\n")

    print("\n[*] ===========================================")
    print("[*] 极化任务准备完毕！")
    print("[*] 请手动检查 0 文件夹的输入文件无误后，执行以下命令批量串行计算：")
    print("    sbatch run_polar_all.sh  (或 sh run_polar_all.sh)")
    print("[*] 等待全部算完后，再次运行 junction 105 进入阶段二处理数据。")
    print("[*] ===========================================\n")

def post_polarization():
    print("\n" + "-"*40)
    print(" [阶段二] 数据提取与极化分支校正")
    print("-"*40)
    print(" (数据后处理逻辑插槽 - 等待你确认阶段一无误后，我们再填入核心 Berry Phase 校正代码)")
    # TODO: 交互式询问 2D/3D
    # TODO: 选择极化方向 (x, y, z)
    # TODO: 读取 OUTCAR, round(ΔP/Pq) 跳跃探测算法实现

def run(args):
    print("="*60)
    print(" [105] 铁电极化 (Berry Phase) 自动化计算模块")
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