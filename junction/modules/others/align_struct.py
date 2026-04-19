import numpy as np
from pymatgen.core import Structure
from scipy.optimize import linear_sum_assignment
import warnings
import itertools
import glob
import os

# 忽略不必要的 pymatgen 警告
warnings.filterwarnings("ignore")

HELP = "[303] 晶体结构对齐与原子精准重排"

def parse_axes(axis_str):
    """解析如 'b,-a,c' 或 'y,-x,z' 的坐标轴映射规则"""
    mapping = []
    signs = []
    parts = axis_str.replace(" ", "").split(',')
    if len(parts) != 3:
        raise ValueError("坐标轴映射必须包含3个部分，用逗号分隔，例如：b,-a,c")
    
    for p in parts:
        p = p.lower()
        sign = -1 if '-' in p else 1
        char = p.replace('-', '').replace('x', 'a').replace('y', 'b').replace('z', 'c')
        if char not in ['a', 'b', 'c']:
            raise ValueError(f"无法识别的坐标轴标识: {p}")
        mapping.append({'a': 0, 'b': 1, 'c': 2}[char])
        signs.append(sign)
        
    return mapping, signs

def auto_match_axes_str(ref_lattice, mob_lattice):
    """基于晶格常数长度差异，自动匹配坐标轴顺序（不判断正负号）"""
    ref_abc = ref_lattice.abc
    mob_abc = mob_lattice.abc
    axis_names = ['a', 'b', 'c']
    
    mapping = []
    used = set()
    for ref_len in ref_abc:
        # 在 mob_abc 中寻找长度最接近且未被使用的轴
        best_idx = min([i for i in range(3) if i not in used], key=lambda i: abs(ref_len - mob_abc[i]))
        mapping.append(best_idx)
        used.add(best_idx)
        
    return ",".join([axis_names[i] for i in mapping])

def align_and_match(ref_struct: Structure, mob_struct: Structure, axis_str: str, origin_shift: list):
    """
    对齐坐标轴、翻转方向，并使用匈牙利算法重排原子顺序
    """
    axis_mapping, axis_signs = parse_axes(axis_str)
    
    # 1. 晶格基矢与坐标的重映射及方向翻转
    old_matrix = mob_struct.lattice.matrix
    new_matrix = np.zeros((3, 3))
    new_fcoords = np.zeros_like(mob_struct.frac_coords)
    
    for i in range(3):
        new_matrix[i] = old_matrix[axis_mapping[i]] * axis_signs[i]
        new_fcoords[:, i] = mob_struct.frac_coords[:, axis_mapping[i]] * axis_signs[i]
        
    trans_mob_struct = Structure(
        lattice=new_matrix,
        species=mob_struct.species,
        coords=new_fcoords,
        coords_are_cartesian=False,
        to_unit_cell=True
    )
    
    # 2. 原点平移 (Origin Shift)
    if any(s != 0.0 for s in origin_shift):
        trans_mob_struct.translate_sites(range(len(trans_mob_struct)), origin_shift, to_unit_cell=True)
        
    # 3. 匈牙利算法精准重排原子顺序
    new_sites = [None] * len(ref_struct)
    total_displacement = 0.0
    
    elements = set([s.specie for s in ref_struct])
    for el in elements:
        ref_idx = [i for i, s in enumerate(ref_struct) if s.specie == el]
        mob_idx = [i for i, s in enumerate(trans_mob_struct) if s.specie == el]
        
        if len(ref_idx) != len(mob_idx):
            raise ValueError(f"元素 {el} 的数量在两个结构中不匹配！")
            
        cost_matrix = np.zeros((len(mob_idx), len(ref_idx)))
        for i, mi in enumerate(mob_idx):
            for j, ri in enumerate(ref_idx):
                dist, _ = trans_mob_struct[mi].distance_and_image(ref_struct[ri])
                cost_matrix[i, j] = dist
                
        # linear_sum_assignment 寻找全局位移最小的组合
        row_ind, col_ind = linear_sum_assignment(cost_matrix)
        
        for r, c in zip(row_ind, col_ind):
            orig_mob_i = mob_idx[r]
            target_ref_i = ref_idx[c]
            new_sites[target_ref_i] = trans_mob_struct[orig_mob_i]
            total_displacement += cost_matrix[r, c]
            
    # 4. 生成最终对齐的结构，保留待调结构自身的晶格以维持真实的物理形貌
    aligned_struct = Structure(
        lattice=trans_mob_struct.lattice,
        species=[s.specie for s in new_sites],
        coords=[s.frac_coords for s in new_sites],
        coords_are_cartesian=False,
        to_unit_cell=True
    )
    
    return aligned_struct, total_displacement

def run(args):
    """Junction 模块标准入口"""
    
    # 激活输入时的 Tab 文件名自动补全功能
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

    print("="*65)
    print(" [303] 晶体结构对齐与原子重排")
    print("="*65)
    
    ref_file = input("\n[*] 请输入参考结构文件 (基准, 保持不变): ").strip().strip('\'" ')
    mob_file = input("[*] 请输入待调结构文件 (发生变换和重排): ").strip().strip('\'" ')
    out_file = input("[*] 请输入输出文件名 (直接回车默认 Aligned_struct.vasp): ").strip().strip('\'" ')
    
    if not out_file:
        out_file = "Aligned_struct.vasp"

    try:
        print("\n[*] 正在读取结构...")
        ref_structure = Structure.from_file(ref_file)
        mob_structure = Structure.from_file(mob_file)
        
        # 自动识别坐标轴映射
        axes_str = auto_match_axes_str(ref_structure.lattice, mob_structure.lattice)
        
        print(f"  [>] 自动识别坐标映射: {axes_str} (基于晶格常数长度)")
        print("  [>] 正在自动搜索最优原点平移...")
        
        best_disp = float('inf')
        best_struct = None
        best_shift = None
        shifts = [0.0, 0.25, 0.5, 0.75]
        
        for shift in itertools.product(shifts, shifts, shifts):
            struct, disp = align_and_match(ref_structure, mob_structure, axes_str, list(shift))
            if disp < best_disp:
                best_disp = disp
                best_struct = struct
                best_shift = list(shift)
                    
        best_struct.to(fmt="poscar", filename=out_file)
        
        print("\n" + "="*65)
        print(" ✅ 对齐成功！")
        print("="*65)
        print(f"  [+] 采用原点平移 (Origin Shift): {best_shift}")
        print(f"  [+] 原子总位移距离求和      : {best_disp:.4f} Å")
        print(f"  [+] 平均每个原子位移        : {best_disp / len(ref_structure):.4f} Å")
        print(f"  [+] 生成文件                : {out_file}")
        print("="*65)
        
    except Exception as e:
        print(f"\n[-] ❌ 发生错误: {e}")