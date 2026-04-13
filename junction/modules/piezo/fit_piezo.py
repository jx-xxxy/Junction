import os
import re
import glob
import numpy as np
from scipy.stats import linregress
import matplotlib as mpl
mpl.use('Agg') 
import matplotlib.pyplot as plt

try:
    import readline
    def path_completer(text, state):
        text = os.path.expanduser(text)
        matches = glob.glob(text + '*')
        if state < len(matches):
            match = matches[state]
            if os.path.isdir(match):
                match += os.sep
            return match
        return None
    readline.set_completer_delims(' \t\n;')
    readline.parse_and_bind("tab: complete")
    readline.set_completer(path_completer)
except ImportError:
    pass

HELP = "[105] 极化应力方法拟合提取 e_ij"

CONV_FACTOR = 16.02176634  # |e|*Ang/Ang^3 -> C/m^2
PURGE_THRESHOLD = 15.0     # 偏离基准点超过此数值的突变点将被剔除

def get_geom(path, is_2d=False):
    """提取基准体积/面积"""
    with open(path, 'r') as f:
        lines = f.readlines()
    s = float(lines[1].strip())
    v1 = np.array([float(x) for x in lines[2].split()])
    v2 = np.array([float(x) for x in lines[3].split()])
    v3 = np.array([float(x) for x in lines[4].split()])
    
    if s < 0:
        if not is_2d: return abs(s)
        vol_unscaled = np.abs(np.dot(v1, np.cross(v2, v3)))
        a = (abs(s) / vol_unscaled)**(1/3)
        return np.linalg.norm(np.cross(v1*a, v2*a))
    else:
        if is_2d: return np.linalg.norm(np.cross(v1*s, v2*s))
        return np.abs(np.dot(v1*s, np.cross(v2*s, v3*s)))

def parse_dipole(filepath):
    """精准提取偶极矩"""
    elc, ion = None, None
    if not os.path.exists(filepath): return None
    try:
        with open(filepath, 'r') as f:
            lines = f.readlines()
        for line in reversed(lines):
            if "Total electronic dipole moment: p[elc]=" in line and elc is None:
                parts = line.split("(")[1].split(")")[0].split()
                elc = np.array([float(x) for x in parts[:3]])
            elif "Ionic dipole moment: p[ion]=" in line and ion is None:
                parts = line.split("(")[1].split(")")[0].split()
                ion = np.array([float(x) for x in parts[:3]])
            if elc is not None and ion is not None: break
        if elc is not None and ion is not None: return elc + ion
    except: pass
    return None

def process_single_strain(target_dir, is_2d=False, idx=None):
    subdirs = []
    for item in os.listdir(target_dir):
        path = os.path.join(target_dir, item)
        if os.path.isdir(path):
            try: subdirs.append((float(item), path))
            except ValueError: pass
    if not subdirs: return None, "空目录"
        
    subdirs.sort(key=lambda x: x[0])
    
    raw_strains, raw_dips = [], []
    ref_idx = -1
    poscar_ref = None
    
    # 1. 提取所有点的数据
    for i, (val, path) in enumerate(subdirs):
        outcar = os.path.join(path, "OUTCAR_pol")
        if not os.path.exists(outcar): outcar = os.path.join(path, "OUTCAR")
        p = parse_dipole(outcar)
        if p is not None:
            raw_strains.append(val)
            raw_dips.append(p)
            if abs(val) < 1e-6: 
                ref_idx = len(raw_strains) - 1
                poscar_ref = os.path.join(path, "POSCAR")
                
    if ref_idx == -1:
        print(f"\n[-] 警告: {os.path.basename(target_dir)} 中未找到 0.0 基准点，跳过。")
        return None, "缺基准点"

    ref_p = raw_dips[ref_idx]
    clean_strains, clean_dips = [], []
    
    print(f"\n[{os.path.basename(target_dir)}] 清洗跳跃点:")
    
    # 2. 剔除突变点
    for s, p in zip(raw_strains, raw_dips):
        diff = np.linalg.norm(p - ref_p)
        if diff > PURGE_THRESHOLD:
            print(f"    [X] 剔除突变点 {s:6.3f}")
        else:
            print(f"    [V] 保留正常点 {s:6.3f}")
            clean_strains.append(s)
            clean_dips.append(p)
            
    if len(clean_strains) < 2:
        return None, "数据不足"
        
    clean_strains = np.array(clean_strains)
    clean_dips = np.array(clean_dips)
    
    # 获取 0.0 点的基准体积，固定不变
    geom_ref = get_geom(poscar_ref, is_2d)
    unit_str = "10^-10 C/m" if is_2d else "C/m^2"
    e_coeffs = []
    
    # 核心物理修复：剪切应变 (4, 5, 6) 的 2 倍因子
    shear_factor = 2.0 if idx in [4, 5, 6] else 1.0
    
    fig, ax = plt.subplots(figsize=(6, 5))
    colors = ['#B22222', '#008B8B', '#4682B4']
    labels = ['x', 'y', 'z']
    
    # 3. 拟合偶极矩差值
    for i in range(3):
        delta_p = clean_dips[:, i] - ref_p[i]
        slope, intercept, r_val, _, _ = linregress(clean_strains, delta_p)
        
        # 公式：e = (dp/d_eta) / V0 * CONV * shear_factor
        e_val = (slope / geom_ref) * CONV_FACTOR * shear_factor
        e_coeffs.append(e_val)
        
        ax.scatter(clean_strains, delta_p, color=colors[i], label=f'$\\Delta P_{labels[i]}$')
        fit_line = slope * clean_strains + intercept
        ax.plot(clean_strains, fit_line, color=colors[i], linestyle='--')
        
        color_code = "\033[1;32m" if r_val**2 > 0.99 else "\033[1;33m"
        print(f"  e_{i+1}{idx or 'j'} = {color_code}{e_val:>8.4f}\033[0m {unit_str} (R²={r_val**2:.6f})")

    plt.legend()
    plt.savefig(os.path.join(target_dir, f"e_fit_{idx or 'j'}.png"))
    plt.close()
    
    return e_coeffs, "success"

def run(args):
    print("="*65)
    print(" [105] 极化应力方法提取 e_ij (基准体积 + 剪切修正)")
    print("="*65)
    
    dim_choice = input("[*] 请选择材料维度: 1) 三维块体 (3D)  2) 二维材料 (2D): ").strip()
    is_2d = True if dim_choice == '2' else False
    
    path_input = input("\n[*] 请输入包含 Strain_ 的工作路径 (默认当前): ").strip().strip('\'" ')
    work_dir = path_input if path_input else "."
    
    strain_dirs = []
    for item in os.listdir(work_dir):
        if item.startswith("Strain_") and os.path.isdir(os.path.join(work_dir, item)):
            match = re.search(r'Strain_([1-6])', item)
            if match: strain_dirs.append((int(match.group(1)), os.path.join(work_dir, item)))
                
    if not strain_dirs:
        print("[-] 当前目录下没找到 Strain_1 ~ 6 文件夹！")
        return
        
    strain_dirs.sort(key=lambda x: x[0])
    e_matrix = np.zeros((3, 6))
    cols = []
    
    for idx, s_dir in strain_dirs:
        coeffs, _ = process_single_strain(s_dir, is_2d, idx)
        if coeffs:
            for i in range(3): e_matrix[i, idx-1] = coeffs[i]
            cols.append(idx)
            
    unit = "10^-10 C/m" if is_2d else "C/m^2"
    
    print("\n" + "="*65)
    print(f" 最终压电张量 e_ij ({unit}) - 未作坐标变换")
    print("="*65)
    print("      XX(1)   YY(2)   ZZ(3)   YZ(4)   ZX(5)   XY(6)")
    for i in range(3):
        row = " ".join([f"{e_matrix[i, j]:8.4f}" if (j+1) in cols else "  ---  " for j in range(6)])
        print(f"{['Px','Py','Pz'][i]}  {row}")
    print("="*65)