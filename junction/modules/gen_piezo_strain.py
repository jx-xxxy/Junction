import os
import shutil
import numpy as np

HELP = "[104] 极化应力方法生成压电计算任务"

def read_poscar(filename="POSCAR"):
    """读取 POSCAR 文件内容及晶格信息"""
    with open(filename, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    scale = float(lines[1].strip())
    lattice = []
    for i in range(2, 5):
        lattice.append([float(x) for x in lines[i].split()])
        
    # 安全检查：检查是否使用了笛卡尔坐标
    is_direct = True
    for line in lines[5:]:
        if line.strip().lower().startswith('c') or line.strip().lower().startswith('k'):
            is_direct = False
            break
        if line.strip().lower().startswith('d'):
            break
            
    if not is_direct:
        print(f"\n[!!! 严重警告 !!!] {filename} 似乎使用的是 Cartesian(笛卡尔) 坐标！")
        print("在施加晶格形变时，笛卡尔坐标的原子绝对位置不会随之改变，物理上是完全错误的！")
        print("强烈建议：请将其转换为 Direct(分数) 坐标后再生成应变任务！\n")

    return lines, scale, lattice

def apply_strain(lattice, mode, eta, is_2d=False):
    """应用 Voigt 形式的应变矩阵"""
    D = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    if mode == 1: D[0][0] += eta
    elif mode == 2: D[1][1] += eta
    elif mode == 3: D[2][2] += eta
    elif mode == 4: 
        D[1][2] += eta / 2.0
        D[2][1] += eta / 2.0
    elif mode == 5: 
        D[0][2] += eta / 2.0
        D[2][0] += eta / 2.0
    elif mode == 6: 
        D[0][1] += eta / 2.0
        D[1][0] += eta / 2.0

    new_lattice = [[0.0]*3 for _ in range(3)]
    for i in range(3):
        for j in range(3):
            new_lattice[i][j] = sum(lattice[i][k] * D[k][j] for k in range(3))
            
    # 如果是二维体系，强行恢复 c 轴（第三行晶格矢量）的绝对数值，避免形变污染真空层
    if is_2d:
        new_lattice[2] = list(lattice[2])
        
    return new_lattice

def write_poscar(filename, original_lines, new_lattice):
    """写入新的形变 POSCAR"""
    with open(filename, 'w', newline='\n') as f:
        f.write(original_lines[0])
        f.write(original_lines[1])
        for row in new_lattice:
            f.write(f" {row[0]:15.10f} {row[1]:15.10f} {row[2]:15.10f}\n")
        for line in original_lines[5:]:
            f.write(line)

def run(args):
    print("="*60)
    print(" [104] 极化应力压电任务生成工具 (完美提交流程版 + 防雪崩修复)")
    print("="*60)
    
    # 基础文件检查
    required_files = ['POSCAR', 'POTCAR', 'KPOINTS', 'INCAR_st', 'INCAR_pi', 'sub.sh']
    missing = [f for f in required_files if not os.path.exists(f)]
    
    if missing:
        print("[-] 错误：目录下文件不全！")
        print(f"[-] 必需: {', '.join(required_files)}")
        print(f"[-] 缺失: {', '.join(missing)}")
        return

    # --- 完美提取 sub.sh 模板 ---
    with open('sub.sh', 'r', encoding='utf-8', errors='ignore') as f:
        all_lines = f.readlines()
        
    template_lines = []
    vasp_cmd = "mpirun vasp_std"
    
    for line in all_lines:
        clean_line = line.replace('\r', '') 
        stripped = clean_line.strip()
        
        # 提取真正的运行命令，强制去除原有的 > vasp.out 这种重定向，防止双重重定向冲突
        if not stripped.startswith('#') and any(k in stripped for k in ['vasp', 'srun', 'mpirun', 'mpiexec']):
            if 'module' not in stripped and 'export' not in stripped and 'source' not in stripped:
                vasp_cmd = stripped.split('>')[0].split('|')[0].strip()
                continue
                
        # 保留 SBATCH 头、环境设置等
        if stripped == '' or stripped.startswith('#') or stripped.startswith('module') or stripped.startswith('export') or stripped.startswith('source') or stripped.startswith('ulimit') or stripped.startswith('cd'):
            template_lines.append(clean_line)
            
    sub_template = "".join(template_lines)
    print(f"[*] 成功解析任务模板，识别运行命令: {vasp_cmd}")

    # --- 体系与参数设置 ---
    sys_type = input("\n[*] 请选择体系维度 (2: 二维体系, 3: 三维体系) [默认 2]: ").strip() or "2"
    is_2d = (sys_type == "2")
    if is_2d:
        print("[+] 已启用二维模式: 将屏蔽z轴应变，并严格固定c轴晶格不变。")
    
    try:
        max_strain = float(input("\n[*] 最大应变范围 (如0.01) [默认 0.01]: ").strip() or "0.01")
        num_points = int(input("[*] 采样点数 (如5, 建议奇数) [默认 5]: ").strip() or "5")
    except ValueError:
        print("[-] 错误: 请输入正确的数字格式。")
        return
        
    strain_values = np.linspace(-max_strain, max_strain, num_points)
    mode_map = {'xx': 1, 'yy': 2, 'zz': 3, 'yz': 4, 'zx': 5, 'xy': 6}
    
    print("\n[*] 方向选择 (xx yy zz yz zx xy, 用空格隔开):")
    if is_2d:
        print("    (提示: 二维体系默认仅包含面内方向 1,2,6)")
    else:
        print("    (提示: 直接回车默认全选 1-6)")
        
    mode_input = input("方向: ").strip().lower()
    
    modes_to_run = []
    if not mode_input:
        modes_to_run = [1, 2, 6] if is_2d else [1, 2, 3, 4, 5, 6]
    else:
        for item in mode_input.replace(',', ' ').split():
            if item in mode_map:
                modes_to_run.append(mode_map[item])
            elif item.isdigit() and 1 <= int(item) <= 6:
                modes_to_run.append(int(item))
                
    modes_to_run = list(set(modes_to_run))
    
    if is_2d:
        filtered = [m for m in modes_to_run if m in [1, 2, 6]]
        if set(modes_to_run) != set(filtered):
            print("[-] 警告: 已自动过滤掉涉及z轴的形变方向 (3,4,5)。")
        modes_to_run = filtered
        
    if not modes_to_run: 
        print("[-] 未选择有效计算方向，退出。")
        return

    modes_to_run.sort()

    orig_lines, scale, lattice = read_poscar("POSCAR")
    abs_potcar = os.path.abspath("POTCAR")
    abs_kpoints = os.path.abspath("KPOINTS")
    abs_incar_st = os.path.abspath("INCAR_st")
    abs_incar_pi = os.path.abspath("INCAR_pi")

    generated_dirs = []
    print("\n[*] 正在部署文件结构...")
    for mode in modes_to_run:
        mode_dir = f"Strain_{mode}"
        generated_dirs.append(mode_dir)
        os.makedirs(mode_dir, exist_ok=True)
        
        eta_dirs = []
        for eta in strain_values:
            eta_str = f"{eta:.4f}"
            eta_dirs.append(eta_str)
            work_dir = os.path.join(mode_dir, eta_str)
            os.makedirs(work_dir, exist_ok=True)
            
            # 写入POSCAR
            write_poscar(os.path.join(work_dir, "POSCAR"), orig_lines, apply_strain(lattice, mode, eta, is_2d))
            shutil.copy(abs_incar_st, os.path.join(work_dir, "INCAR_st"))
            shutil.copy(abs_incar_pi, os.path.join(work_dir, "INCAR_pi"))
            
            for src, name in [(abs_potcar, "POTCAR"), (abs_kpoints, "KPOINTS")]:
                dst = os.path.join(work_dir, name)
                shutil.copy(src, dst)
            
        # 生成防雪崩版合并运行脚本 run_all.sh
        sub_script_path = os.path.join(mode_dir, "run_all.sh")
        with open(sub_script_path, 'w', newline='\n') as f:
            f.write(sub_template.strip() + "\n\n")
            f.write(f"STRAIN_DIRS=\"{' '.join(eta_dirs)}\"\n\n")
            f.write("for dir in $STRAIN_DIRS; do\n")
            f.write("    echo \"=========================================\"\n")
            f.write("    echo \"==> Processing: $dir\"\n")
            
            # 核心防雪崩修复1：使用 ./$dir 强制声明路径，并且一旦进不去立刻强杀任务，防止在外层瞎算
            f.write("    cd \"./$dir\" || { echo \"[FATAL ERROR] 无法进入 $dir 目录，脚本强制终止以保护文件系统！\"; exit 1; }\n\n")
            
            f.write("    # 1. 结构弛豫 (st)\n")
            f.write("    cp INCAR_st INCAR\n")
            f.write(f"    {vasp_cmd} > log.st 2>&1\n")
            
            f.write("    # 容错检查\n")
            f.write("    if [ ! -s CONTCAR ]; then\n")
            f.write("        echo \"  [ERROR] 结构弛豫失败或CONTCAR为空，跳过极化计算。\"\n")
            f.write("        cd .. || exit 1\n")
            f.write("        continue\n")
            f.write("    fi\n\n")
            
            f.write("    cp OUTCAR OUTCAR_st\n")
            f.write("    cp CONTCAR POSCAR\n\n")
            
            f.write("    # 2. 极化计算 (pi)\n")
            f.write("    cp INCAR_pi INCAR\n")
            f.write(f"    {vasp_cmd} > log.pi 2>&1\n")
            f.write("    cp OUTCAR OUTCAR_pi\n\n")
            
            # 核心防雪崩修复2：退回原目录同样加锁
            f.write("    cd .. || exit 1\n")
            f.write("done\n")
            f.write("echo \"ALL DONE\"\n")
            
        print(f"  [+] 已准备: {mode_dir} ({len(strain_values)} 个应变点)")

    # --- 自动提交功能 ---
    if generated_dirs:
        print("\n" + "="*60)
        submit = input("[?] 是否立刻将生成的任务提交到 Slurm 队列? (y/n, 默认 n): ").strip().lower()
        if submit == 'y':
            root_cwd = os.getcwd()
            for d in generated_dirs:
                os.chdir(d)
                print(f"  [>] 正在提交: {d}/run_all.sh ...")
                os.system("sbatch run_all.sh")
                os.chdir(root_cwd)
            print("\n[+] 所有任务已提交至队列。")
        else:
            print("\n[*] 任务已生成，请稍后手动进入目录执行 sbatch run_all.sh。")
    
    print("="*60)