import numpy as np
import sys

HELP = "[102] 压电张量坐标系转换 (支持矩阵块粘贴)"

def get_rotation_matrix(mapping):
    """
    根据用户输入的映射 (如 'c b a') 生成旋转矩阵 R。
    'c b a' 表示新的 x 轴是旧的 c, 新的 y 是旧的 b, 新的 z 是旧的 a。
    """
    mapping = mapping.lower().split()
    if len(mapping) != 3:
        raise ValueError("请输入三个轴的映射，例如 'c b a'")
    
    # 定义旧坐标系单位向量: a=(1,0,0), b=(0,1,0), c=(0,0,1)
    old_axes = {'a': [1, 0, 0], 'b': [0, 1, 0], 'c': [0, 0, 1]}
    
    R = np.zeros((3, 3))
    try:
        for i, axis_name in enumerate(mapping):
            R[i] = old_axes[axis_name]
    except KeyError:
        raise ValueError("映射字符只能是 a, b, 或 c")
    
    return R

def transform_d_matrix(d_old, R):
    """
    使用张量转换原理变换 3x6 压电矩阵。
    """
    # 1. 扩展 3x6 -> 3x3x3
    # Voigt 顺序: 11(0), 22(1), 33(2), 23(3), 31(4), 12(5)
    D = np.zeros((3, 3, 3))
    voigt_map = [(0,0), (1,1), (2,2), (1,2), (0,2), (0,1)]
    
    for i in range(3):
        for m in range(6):
            j, k = voigt_map[m]
            val = d_old[i, m]
            if m >= 3:
                val /= 2.0
            D[i, j, k] = D[i, k, j] = val

    # 2. 张量旋转: D'_{abc} = R_ai * R_bj * R_ck * D_ijk
    D_new = np.einsum('ai,bj,ck,ijk->abc', R, R, R, D)

    # 3. 缩回 3x3x3 -> 3x6
    d_new = np.zeros((3, 6))
    for a in range(3):
        for m in range(6):
            b, c = voigt_map[m]
            val = D_new[a, b, c]
            if m >= 3:
                val *= 2.0
            d_new[a, m] = val
            
    return d_new

def run(args):
    """Junction 模块标准入口"""
    print("="*60)
    print(" [102] 压电矩阵坐标变换工具")
    print("="*60)
    
    print("\n[*] 请粘贴/输入 3x6 矩阵数据 (共 18 个数字):")
    print("    (输入完成后按 Enter，若未自动运行请按 Ctrl+D 结束读取)")
    
    # 读取所有输入并提取数字
    all_data = []
    try:
        # 持续读取直到获得至少 18 个数字
        while len(all_data) < 18:
            line = sys.stdin.readline()
            if not line: break
            all_data.extend(line.split())
        
        if len(all_data) < 18:
            print(f"[-] 错误: 识别到的数字量不足 (仅找到 {len(all_data)} 个)，需要 18 个。")
            return
            
        d_old = np.array([float(x) for x in all_data[:18]]).reshape(3, 6)
    except Exception as e:
        print(f"[-] 错误: 矩阵解析失败。请确保输入的是纯数字。({e})")
        return

    print("\n[当前识别矩阵]:")
    labels = ['x', 'y', 'z']
    for i, row in enumerate(d_old):
        print(f"{labels[i]}  " + " ".join([f"{x:8.2f}" for x in row]))

    print("\n[*] 请输入新坐标系的轴向映射 (如 'c b a' 表示极化轴 X 变为 Z):")
    mapping_str = input("映射关系 (a b c -> ? ? ?): ")
    
    try:
        R = get_rotation_matrix(mapping_str)
        d_transformed = transform_d_matrix(d_old, R)
        
        print("\n" + "="*60)
        print(f" 变换后的矩阵 (映射结果: {mapping_str})")
        print("="*60)
        print("      XX      YY      ZZ      YZ      ZX      XY")
        for i, row in enumerate(d_transformed):
            row_str = " ".join([f"{x:8.2f}" for x in row])
            print(f"{labels[i]}  {row_str}")
        print("="*60)
        
    except Exception as e:
        print(f"[-] 处理失败: {e}")