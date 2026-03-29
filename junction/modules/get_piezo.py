import numpy as np
import os
import re

HELP = "[101] 提取 OUTCAR 压电/弹性张量并计算 d_ij"

def parse_outcar(filename="OUTCAR"):
    if not os.path.exists(filename):
        print(f"[-] 错误: {filename} 不存在！")
        return None

    e_elec = None
    e_ionic = None
    c_ij = None

    with open(filename, 'r') as f:
        content = f.read()

    # 1. 提取电子压电贡献 (C/m^2)
    elec_match = re.search(r"PIEZOELECTRIC TENSOR.*\(C/m\^2\)\s+XX\s+YY\s+ZZ\s+XY\s+YZ\s+ZX\s+-+\s+x\s+([ \d\.-]+)\s+y\s+([ \d\.-]+)\s+z\s+([ \d\.-]+)", content)
    if elec_match:
        e_elec = np.array([
            [float(x) for x in elec_match.group(1).split()],
            [float(x) for x in elec_match.group(2).split()],
            [float(x) for x in elec_match.group(3).split()]
        ])

    # 2. 提取离子压电贡献 (C/m^2)
    ionic_match = re.search(r"PIEZOELECTRIC TENSOR IONIC CONTR.*?\n\s+XX\s+YY\s+ZZ\s+XY\s+YZ\s+ZX\s+-+\s+x\s+([ \d\.-]+)\s+y\s+([ \d\.-]+)\s+z\s+([ \d\.-]+)", content)
    if ionic_match:
        e_ionic = np.array([
            [float(x) for x in ionic_match.group(1).split()],
            [float(x) for x in ionic_match.group(2).split()],
            [float(x) for x in ionic_match.group(3).split()]
        ])

    # 3. 提取弹性常数 (kBar)
    elastic_match = re.search(r"TOTAL ELASTIC MODULI \(kBar\)\s+Direction\s+XX\s+YY\s+ZZ\s+XY\s+YZ\s+ZX\s+-+\s+XX\s+([ \d\.-]+)\s+YY\s+([ \d\.-]+)\s+ZZ\s+([ \d\.-]+)\s+XY\s+([ \d\.-]+)\s+YZ\s+([ \d\.-]+)\s+ZX\s+([ \d\.-]+)", content)
    if elastic_match:
        c_ij = np.array([
            [float(x) for x in elastic_match.group(1).split()],
            [float(x) for x in elastic_match.group(2).split()],
            [float(x) for x in elastic_match.group(3).split()],
            [float(x) for x in elastic_match.group(4).split()],
            [float(x) for x in elastic_match.group(5).split()],
            [float(x) for x in elastic_match.group(6).split()]
        ])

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
    print(f"\n[{name}] (3x6):")
    print("      XX      YY      ZZ      XY      YZ      ZX")
    labels = ['x', 'y', 'z']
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
    
    print_matrix("总压电应力矩阵 e_ij (C/m^2)", e_total, precision=4)
    print_matrix("压电应变矩阵 d_ij (pC/N)", d_ij, precision=2)

    print("\n" + "-"*65)
    print("[*] 提示: 结果基于 VASP 原始坐标系 (列: XX, YY, ZZ, XY, YZ, ZX)")
    print("[*] 如需对标文献，请根据极化轴方向手动置换坐标。")
    print("-" * 65)