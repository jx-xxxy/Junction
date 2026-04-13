import numpy as np
import os
import re
import glob

# ==========================================
# 尝试激活终端的 Tab 键路径自动补全功能
# ==========================================
try:
    import readline
    def path_completer(text, state):
        """路径自动补全器"""
        text = os.path.expanduser(text)
        matches = glob.glob(text + '*')
        if state < len(matches):
            match = matches[state]
            if os.path.isdir(match):
                match += os.sep
            return match
        return None

    # 设置补全的分隔符，并绑定 Tab 键
    readline.set_completer_delims(' \t\n;')
    readline.parse_and_bind("tab: complete")
    readline.set_completer(path_completer)
except ImportError:
    pass # Windows 默认无 readline，不报错

HELP = "[103] 跨文件夹合并计算 d_ij (支持单独提取 e_ij)"

def extract_e_tensor(filepath):
    """从指定 OUTCAR 提取总压电应力矩阵 e_ij"""
    if not os.path.exists(filepath):
        return None, f"文件不存在: {filepath}"
        
    with open(filepath, 'r') as f:
        content = f.read()
        
    e_elec, e_ionic = None, None
    # 提取电子贡献
    elec_match = re.search(r"PIEZOELECTRIC TENSOR.*\(C/m\^2\)\s+XX\s+YY\s+ZZ\s+XY\s+YZ\s+ZX\s+-+\s+x\s+([ \d\.-]+)\s+y\s+([ \d\.-]+)\s+z\s+([ \d\.-]+)", content)
    if elec_match:
        e_elec = np.array([[float(x) for x in elec_match.group(i).split()] for i in (1, 2, 3)])
        
    # 提取离子贡献
    ionic_match = re.search(r"PIEZOELECTRIC TENSOR IONIC CONTR.*?\n\s+XX\s+YY\s+ZZ\s+XY\s+YZ\s+ZX\s+-+\s+x\s+([ \d\.-]+)\s+y\s+([ \d\.-]+)\s+z\s+([ \d\.-]+)", content)
    if ionic_match:
        e_ionic = np.array([[float(x) for x in ionic_match.group(i).split()] for i in (1, 2, 3)])
        
    if e_elec is not None and e_ionic is not None:
        return e_elec + e_ionic, "success"
    return None, "未在文件中找到完整的电子与离子压电张量"

def extract_c_tensor(filepath):
    """从指定 OUTCAR 提取弹性常数矩阵 C_ij"""
    if not os.path.exists(filepath):
        return None, f"文件不存在: {filepath}"
        
    with open(filepath, 'r') as f:
        content = f.read()
        
    match = re.search(r"TOTAL ELASTIC MODULI \(kBar\)\s+Direction\s+XX\s+YY\s+ZZ\s+XY\s+YZ\s+ZX\s+-+\s+XX\s+([ \d\.-]+)\s+YY\s+([ \d\.-]+)\s+ZZ\s+([ \d\.-]+)\s+XY\s+([ \d\.-]+)\s+YZ\s+([ \d\.-]+)\s+ZX\s+([ \d\.-]+)", content)
    if match:
        return np.array([[float(x) for x in match.group(i).split()] for i in range(1, 7)]), "success"
    return None, "未在文件中找到弹性常数矩阵 (TOTAL ELASTIC MODULI)"

def print_matrix(name, matrix, precision=3):
    print(f"\n[{name}]:")
    print("      XX      YY      ZZ      XY      YZ      ZX")
    labels = ['x', 'y', 'z']
    for i, row in enumerate(matrix):
        row_str = " ".join([f"{x:8.{precision}f}" for x in row])
        print(f"{labels[i]}  {row_str}")

def get_outcar_path(prompt_text):
    """获取路径，支持拖拽净化与默认值处理"""
    # .strip('\'" ') 可以完美去掉 Windows 拖拽文件进终端时自动添加的引号和空格
    path = input(prompt_text).strip().strip('\'" ')
    
    if not path:
        return "OUTCAR"
    if os.path.isdir(path):
        return os.path.join(path, "OUTCAR")
    return path

def run(args):
    """Junction 模块标准入口"""
    print("="*65)
    print(" [103] 跨文件夹提取压电参数 (e_ij / d_ij)")
    print("="*65)
    
    # 增加灵活的提问环节
    only_e_input = input("\n[?] 是否仅提取 e_ij (不计算 d_ij) ? (y/n, 默认 n): ").strip().lower()
    only_e = (only_e_input == 'y')
    
    # 提取 e_ij 总是需要的
    path_e = get_outcar_path("\n[*] 请输入计算了 e_ij (压电应力) 的文件夹或 OUTCAR 路径\n    (留空则默认当前目录 ./OUTCAR): ")
    e_total, msg_e = extract_e_tensor(path_e)
    
    if e_total is None:
        print(f"[-] 提取 e_ij 失败: {msg_e}")
        return
    print(f"[+] 成功从 {path_e} 提取 e_ij")

    # 如果用户只想要 e_ij，打印完就可以下班了
    if only_e:
        print("\n" + "="*65)
        print(" 计算结果 (仅 e_ij)")
        print("="*65)
        print_matrix("总压电应力矩阵 e_ij (C/m^2)", e_total, precision=4)
        print("="*65)
        return

    # 只有当用户没有输入 y，才继续询问 C_ij 并计算 d_ij
    path_c = get_outcar_path("\n[*] 请输入计算了 C_ij (弹性常数) 的文件夹或 OUTCAR 路径\n    (留空则默认当前目录 ./OUTCAR): ")
    
    c_kbar, msg_c = extract_c_tensor(path_c)
    if c_kbar is None:
        print(f"[-] 提取 C_ij 失败: {msg_c}")
        return
    print(f"[+] 成功从 {path_c} 提取 C_ij")

    # 换算与计算
    c_gpa = c_kbar * 0.1
    try:
        s_ij = np.linalg.inv(c_gpa)
    except np.linalg.LinAlgError:
        print("[-] 错误: 弹性常数矩阵奇异，无法求逆！")
        return

    # 计算 d_ij (换算至 pC/N)
    d_ij = np.dot(e_total, s_ij) * 1000

    print("\n" + "="*65)
    print(" 计算结果 (包含换算 d_ij)")
    print("="*65)
    print_matrix("总压电应力矩阵 e_ij (C/m^2)", e_total, precision=4)
    print_matrix("压电应变矩阵 d_ij (pC/N)", d_ij, precision=2)
    print("="*65)