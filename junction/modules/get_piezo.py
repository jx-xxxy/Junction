import numpy as np
import os

HELP = "[101] 提取 OUTCAR 压电/弹性张量并计算 d_ij"

def _is_float(s):
    try:
        float(s)
        return True
    except ValueError:
        return False

def extract_block(lines, start_idx, row_labels):
    """鲁棒的区块扫描器，无视空格数量变化"""
    matrix = []
    idx = start_idx
    # 往下寻找第一条 ---------- 分割线
    while idx < len(lines) and '---' not in lines[idx]:
        idx += 1
    idx += 1
    
    for label in row_labels:
        # 在下一条分割线之前寻找目标行
        while idx < len(lines) and '---' not in lines[idx]:
            parts = lines[idx].strip().split()
            if parts and parts[0] == label:
                # 提取这一行的所有有效数字，取前 6 列
                row_data = [float(x) for x in parts[1:] if _is_float(x)]
                if len(row_data) >= 6:
                    matrix.append(row_data[:6])
                break
            idx += 1
            
    if len(matrix) == len(row_labels):
        return np.array(matrix)
    return None

def parse_outcar(filename="OUTCAR"):
    if not os.path.exists(filename):
        print(f"[-] 错误: {filename} 不存在！")
        return None

    with open(filename, 'r') as f:
        lines = f.readlines()

    e_elec, e_ionic, c_ij = None, None, None

    for i, line in enumerate(lines):
        # 1. 提取电子压电贡献
        if "PIEZOELECTRIC TENSOR" in line and "(C/m^2)" in line and "IONIC" not in line:
            res = extract_block(lines, i, ['x', 'y', 'z'])
            if res is not None: e_elec = res
            
        # 2. 提取离子压电贡献
        elif "PIEZOELECTRIC TENSOR IONIC CONTR" in line and "(C/m^2)" in line:
            res = extract_block(lines, i, ['x', 'y', 'z'])
            if res is not None: e_ionic = res
            
        # 3. 提取弹性常数 (提取最后一次出现的 TOTAL ELASTIC MODULI)
        elif "TOTAL ELASTIC MODULI (kBar)" in line:
            res = extract_block(lines, i, ['XX', 'YY', 'ZZ', 'XY', 'YZ', 'ZX'])
            if res is not None: c_ij = res

    # 检查数据完整性
    missing = []
    if e_elec is None: missing.append("电子压电 (Electronic Piezo)")
    if e_ionic is None: missing.append("离子压电 (Ionic Piezo)")
    if c_ij is None: missing.append("弹性常数 (Elastic Moduli)")

    if missing:
        print(f"[-] 警告: 以下数据未能提取成功: {', '.join(missing)}")
        return None

    return e_elec, e_ionic, c_ij

def print_matrix(name, matrix, precision=3):
    rows, cols = matrix.shape
    print(f"\n[{name}] ({rows}x{cols}):")
    print("      XX      YY      ZZ      XY      YZ      ZX")
    # 动态适配 3x6(压电) 和 6x6(弹性) 矩阵的行标签
    if rows == 3:
        labels = [' x', ' y', ' z']
    elif rows == 6:
        labels = ['XX', 'YY', 'ZZ', 'XY', 'YZ', 'ZX']
    else:
        labels = [str(i) for i in range(rows)]
        
    for i, row in enumerate(matrix):
        row_str = " ".join([f"{x:8.{precision}f}" for x in row])
        print(f"{labels[i]}  {row_str}")

def run(args):
    """Junction 模块标准入口"""
    res = parse_outcar()
    if res is None: return
    e_elec, e_ionic, c_kbar = res

    # 1. 总压电应力常数 e_ij (C/m^2)
    e_total = e_elec + e_ionic

    # 2. 弹性常数单位换算 (kBar -> GPa) 并求逆得到柔度矩阵 S (1/GPa)
    c_gpa = c_kbar * 0.1
    try:
        s_ij = np.linalg.inv(c_gpa)
    except np.linalg.LinAlgError:
        print("[-] 错误: 弹性常数矩阵奇异，无法求逆！")
        return

    # 3. 计算 d = e * S (换算单位 pC/N)
    d_ij = np.dot(e_total, s_ij) * 1000

    print("="*65)
    print(" [101] VASP 压电系数全矩阵提取工具")
    print("="*65)
    
    # --- 新增：打印换算后的弹性常数矩阵 C_ij (GPa) ---
    print_matrix("弹性常数矩阵 C_ij (GPa)", c_gpa, precision=2)
    
    print_matrix("总压电应力矩阵 e_ij (C/m^2)", e_total, precision=4)
    print_matrix("压电应变矩阵 d_ij (pC/N)", d_ij, precision=2)

    print("\n" + "-"*65)
    print("[*] 提示: 结果基于 VASP 原始坐标系 (列: XX, YY, ZZ, XY, YZ, ZX)")
    print("[*] 如需对标文献，请根据极化轴方向手动置换坐标。")
    print("-" * 65)

if __name__ == '__main__':
    run(None)