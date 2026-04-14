import os
import glob
import readline
import warnings
import re
import numpy as np
from pymatgen.core import Structure

# 忽略 Pymatgen 的常规警告
warnings.filterwarnings("ignore")

# cli.py 会自动读取这个帮助信息和序号
HELP = "[203] 坐标轴变换 (POSCAR) - 支持 xyz 映射为 yzx, yz-x 等"

def parse_axes(axis_str):
    """解析坐标轴映射规则，使用正则提取，完美支持无逗号输入如 'yz-x'"""
    s = axis_str.replace(" ", "").replace(",", "")
    # 使用正则匹配捕获 [+-]?[xyz] 结构
    matches = re.findall(r'([+-]?[xyz])', s.lower())
    
    if len(matches) != 3:
        raise ValueError(f"无法正确解析: '{axis_str}'。必须包含完整的xyz部分，例如 yzx 或 yz-x")

    mapping = []
    signs = []
    for p in matches:
        sign = -1 if '-' in p else 1
        char = p[-1] # 最后一个字符一定是 x, y 或 z
        mapping.append({'x': 0, 'y': 1, 'z': 2}[char])
        signs.append(sign)

    # 检查是否同时包含了 x, y, z 三个轴
    if set(mapping) != {0, 1, 2}:
        raise ValueError("坐标轴映射必须包含完整的 x, y, z（不能重复或遗漏）")
        
    return mapping, signs

def write_poscar_manual(filename, struct, new_matrix, new_fcoords):
    """手动写入 POSCAR：完美绕过 Pymatgen 对左手系（负体积）晶格的严格报错限制"""
    # 自动将坐标利用周期性边界条件归一化到 [0, 1) 内部
    new_fcoords = np.mod(new_fcoords, 1.0)
    
    with open(filename, 'w') as f:
        f.write("Transformed by Junction\n")
        f.write("1.0\n")
        # 写入新的晶格基矢
        for vec in new_matrix:
            f.write(f"  {vec[0]:.10f}  {vec[1]:.10f}  {vec[2]:.10f}\n")
        
        # 统计元素种类和数量，保持原有顺序
        unique_elements = []
        counts = []
        for site in struct:
            sp = site.species_string
            if not unique_elements or sp != unique_elements[-1]:
                unique_elements.append(sp)
                counts.append(1)
            else:
                counts[-1] += 1
                
        f.write("  " + "  ".join(unique_elements) + "\n")
        f.write("  " + "  ".join(map(str, counts)) + "\n")
        f.write("Direct\n")
        
        # 写入新的分数坐标
        for coord in new_fcoords:
            f.write(f"  {coord[0]:.10f}  {coord[1]:.10f}  {coord[2]:.10f}\n")

def run(args):
    """Junction CLI 统一的入口函数"""
    
    # 激活输入时的 Tab 文件名自动补全功能
    try:
        def path_completer(text, state):
            matches = glob.glob(text + '*')
            return matches[state] if state < len(matches) else None
            
        readline.set_completer_delims(' \t\n;')
        readline.parse_and_bind("tab: complete")
        readline.set_completer(path_completer)
    except Exception:
        pass # Windows 环境下可能没有 readline，直接忽略

    print("\n=== POSCAR 坐标轴与基矢变换工具 ===")
    in_file = input("请输入待变换的结构文件 (直接回车默认 POSCAR): ").strip()
    if not in_file:
        in_file = "POSCAR"

    if not os.path.exists(in_file):
        print(f"❌ 找不到文件: {in_file}")
        return

    print("\n💡 提示：支持直接连写或用逗号隔开，允许带负号。")
    print("   示例 1：想测试不同晶向 (xyz -> yzx)，请输入: yzx")
    print("   示例 2：想做极化翻转/镜像 (xyz -> yz-x)，请输入: yz-x")
    axis_str = input("请输入变换规则: ").strip()
    
    print("\n💡 关键选择：")
    print("   [y] (默认): 同时变换晶格基矢和原子坐标。结构在物理上保持原样，常用于测试不同晶向。")
    print("   [n]: 保持晶格不变，仅变换原子分数坐标。原子发生实际物理位移，常用于铁电极化切换。")
    transform_lattice = input("是否同时对晶格基矢进行变换？(y/n): ").strip().lower()
    if not transform_lattice:
        transform_lattice = 'y'
        
    out_file = input("\n请输入输出文件名 (直接回车默认 POSCAR_trans): ").strip()
    if not out_file:
        out_file = "POSCAR_trans"

    try:
        struct = Structure.from_file(in_file)
        axis_mapping, axis_signs = parse_axes(axis_str)
        
        # 1. 变换基矢 (核心修正：同时置换行与列，保证正交晶格依然是对角矩阵)
        if transform_lattice == 'n':
            new_matrix = struct.lattice.matrix
        else:
            new_matrix = np.zeros((3, 3))
            for i in range(3):
                for j in range(3):
                    new_matrix[i, j] = struct.lattice.matrix[axis_mapping[i], axis_mapping[j]] * axis_signs[i] * axis_signs[j]
                
        # 2. 变换原子分数坐标
        new_fcoords = np.zeros_like(struct.frac_coords)
        for i in range(3):
            new_fcoords[:, i] = struct.frac_coords[:, axis_mapping[i]] * axis_signs[i]

        # 核心：使用自己写的方法绕开 Pymatgen 导出，生成最终的 POSCAR
        write_poscar_manual(out_file, struct, new_matrix, new_fcoords)
        
        print(f"\n✅ 变换成功！")
        print(f"坐标规则: x,y,z -> {axis_str}")
        print(f"晶格基矢: {'跟随坐标发生变换 (完美保持晶格对角化)' if transform_lattice != 'n' else '保持不变 (实现物理位移)'}")
        print(f"结果已保存至: {out_file}")

    except Exception as e:
        print(f"\n❌ 发生错误: {e}")