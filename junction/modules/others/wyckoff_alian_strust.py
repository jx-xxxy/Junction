#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import re
import numpy as np

HELP = "[305] 规范化 POSCAR：自定义重排坐标轴并按Wyckoff排序及标注"

def setup_tab_complete():
    try:
        import readline
        import glob
        
        def path_completer(text, state):
            text = os.path.expanduser(text)
            results = glob.glob(text + '*')
            matches = []
            for res in results:
                if os.path.isdir(res):
                    matches.append(res + os.sep)
                else:
                    matches.append(res)
            matches.sort()
            return matches[state] if state < len(matches) else None

        readline.set_completer_delims(' \t\n;')
        readline.parse_and_bind("tab: complete")
        readline.set_completer(path_completer)
    except ImportError:
        pass

def parse_axes(axis_str):
    s = axis_str.replace(" ", "").replace(",", "")
    matches = re.findall(r'([+-]?[xyz])', s.lower())
    
    if len(matches) != 3 or set([p[-1] for p in matches]) != {'x', 'y', 'z'}:
        raise ValueError(f"坐标轴映射格式错误: '{axis_str}'。必须包含且仅包含 x,y,z")

    axis_order = []
    axis_signs = []
    for p in matches:
        sign = -1 if '-' in p else 1
        char = p[-1]
        axis_order.append({'x': 0, 'y': 1, 'z': 2}[char])
        axis_signs.append(sign)

    return axis_order, axis_signs

def run(args):
    print("\n" + "="*60)
    print("  启动模块 [305] - POSCAR 标准化 (自定义坐标轴 + Wyckoff 聚类标注)")
    print("="*60)

    setup_tab_complete()
    
    # 1. 交互式获取文件名
    filename = input("  请输入需要标准化的 POSCAR 文件路径 (支持 Tab) [默认: POSCAR]: ").strip()
    if not filename:
        filename = "POSCAR"
        
    if not os.path.exists(filename):
        print(f"  [-] 错误: 文件 '{filename}' 不存在。")
        return

    # 2. 交互式获取坐标轴映射关系
    print("\n  💡 提示: 输入如 xyz(不变), yzx(测试晶向), xy-z(铁电反转)")
    axis_map_str = input("  请输入坐标轴重排规则 [默认: xyz]: ").strip().lower()
    if not axis_map_str:
        axis_map_str = 'xyz'
        
    try:
        axis_order, axis_signs = parse_axes(axis_map_str)
    except ValueError as e:
        print(f"  [-] {e}")
        return

    # 3. 是否同时变换晶格
    print("\n  💡 提示：")
    print("   [y] (默认): 同时变换晶格基矢和原子坐标。结构在物理上保持原样，常用于测试不同晶向。")
    print("   [n]: 保持晶格不变，仅变换原子分数坐标。原子发生实际物理位移，常用于铁电极化切换。")
    transform_lattice = input("  是否同时对晶格基矢进行变换？(y/n) [默认: y]: ").strip().lower()
    if not transform_lattice:
        transform_lattice = 'y'

    # 4. 交互式获取元素重排需求
    target_elements_str = input("\n  请输入目标元素顺序 (如: Ce Ta N) [直接回车表示不重排]: ").strip()
    do_sort = bool(target_elements_str)
    if do_sort:
        target_elements = [e.strip() for e in target_elements_str.split()]

    # 5. 交互式获取输出文件名
    default_out = filename + "_std" if "POSCAR" not in filename.upper() else filename.replace("POSCAR", "POSCAR_std")
    out_filename = input(f"\n  请输入输出文件名 [默认: {default_out}]: ").strip()
    if not out_filename:
        out_filename = default_out

    # 6. 底层解析 POSCAR 文件，保护所有注释信息
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            lines = [l.strip() for l in f.readlines()]
            
        title = lines[0]
        scale = float(lines[1])
        lattice = np.array([[float(x) for x in lines[i].split()] for i in range(2, 5)])
        
        element_names = lines[5].split()
        counts = [int(x) for x in lines[6].split()]
        start_idx = 7
        
        sel_dyn = False
        if lines[start_idx].lower().startswith('s'):
            sel_dyn = True
            start_idx += 1
            
        is_direct = lines[start_idx].lower().startswith('d')
        
        atoms = []
        line_idx = start_idx + 1
        for el, count in zip(element_names, counts):
            for _ in range(count):
                parts = lines[line_idx].split()
                coord = np.array([float(parts[0]), float(parts[1]), float(parts[2])])
                
                rest = parts[3:]
                if sel_dyn:
                    dyn_flags = rest[:3]
                    comment_parts = rest[3:]
                else:
                    dyn_flags = []
                    comment_parts = rest
                    
                atoms.append({
                    'element': el,
                    'coord': coord,
                    'dyn': dyn_flags,
                    'comment': " ".join(comment_parts)
                })
                line_idx += 1
    except Exception as e:
        print(f"  [-] 解析 POSCAR 失败: {e}")
        return

    if not is_direct:
        inv_lattice = np.linalg.inv(lattice)
        for atom in atoms:
            atom['coord'] = atom['coord'] @ inv_lattice

    if do_sort:
        unique_elements = set(a['element'] for a in atoms)
        for el in unique_elements:
            if el not in target_elements:
                print(f"  [-] 错误: 原文件中存在元素 '{el}'，但您输入的顺序 '{target_elements_str}' 中未包含！")
                return

    # 7. 晶格基矢变换：严格采用双重循环映射，保持正交晶格对角矩阵结构，且绝不引入负号
    print(f"\n  [*] 正在执行变换: {axis_map_str} ...")
    if transform_lattice == 'n':
        new_lattice = lattice.copy()
    else:
        new_lattice = np.zeros((3, 3))
        for i in range(3):
            for j in range(3):
                new_lattice[i, j] = lattice[axis_order[i], axis_order[j]]

    # 8. 坐标变换：映射新轴向，并处理 1-z 反转
    for atom in atoms:
        new_c = np.zeros(3)
        for i in range(3):
            # 步骤 1: 将旧维度的坐标赋值给新维度
            new_c[i] = atom['coord'][axis_order[i]]
            
            # 步骤 2: 严格遵循 -z 即 1.0 - z，仅对坐标反转
            if axis_signs[i] == -1:
                new_c[i] = 1.0 - new_c[i]
                
        atom['coord'] = new_c % 1.0

    # 9. Spglib 晶体学对称性分析 & 注释清洗
    print("  [*] 正在进行 Spglib 对称性分析并标注 Wyckoff 位置...")
    try:
        import spglib
        current_elements = target_elements if do_sort else list(dict.fromkeys(a['element'] for a in atoms))
        elem_to_int = {el: i+1 for i, el in enumerate(current_elements)}
        
        positions = [a['coord'] for a in atoms]
        numbers = [elem_to_int[a['element']] for a in atoms]
        
        cell = (new_lattice, positions, numbers)
        dataset = spglib.get_symmetry_dataset(cell, symprec=1e-3)
        
        if dataset is None:
            print("  [-] 警告: Spglib 无法识别结构对称性，跳过 Wyckoff 标注。")
            for a in atoms: 
                a['sym_class'] = 0
        else:
            equiv_atoms = dataset['equivalent_atoms']
            wyckoffs = dataset['wyckoffs']
            sg_number = dataset['number']
            sg_symbol = dataset['international']
            print(f"  [+] 成功识别空间群: {sg_symbol} (No.{sg_number})")
            
            for i, a in enumerate(atoms):
                a['sym_class'] = equiv_atoms[i]
                wyckoff_mark = f"Wyckoff: {wyckoffs[i]}_{equiv_atoms[i]}"
                a['comment'] = re.sub(r'\s*Wyckoff:\s*\w+_\d+', '', a['comment']).strip()
                if a['comment']:
                    a['comment'] += f"  {wyckoff_mark}"
                else:
                    a['comment'] = wyckoff_mark
    except ImportError:
        print("  [-] 警告: 未安装 spglib 库，跳过对称性分析。")
        for a in atoms: 
            a['sym_class'] = 0

    # 10. 排序逻辑
    if do_sort:
        print(f"  [*] 正在重排元素顺序为: {' '.join(target_elements)} ...")
        def sort_key(atom):
            el_idx = target_elements.index(atom['element'])
            sym_class = atom['sym_class']
            x, y, z = np.round(atom['coord'], decimals=3)
            return (el_idx, sym_class, x, y, z)
            
        atoms.sort(key=sort_key)

    out_elements = []
    out_counts = []
    for atom in atoms:
        el = atom['element']
        if not out_elements or out_elements[-1] != el:
            out_elements.append(el)
            out_counts.append(1)
        else:
            out_counts[-1] += 1

    # 11. 写入输出文件
    try:
        with open(out_filename, 'w', encoding='utf-8') as f:
            f.write(f"Standardized by Junction | Rule: {axis_map_str}\n")
            f.write(f"    {scale:12.8f}\n")
            for v in new_lattice:
                f.write(f"    {v[0]:15.10f}  {v[1]:15.10f}  {v[2]:15.10f}\n")
            
            f.write(f"    {'  '.join(out_elements)}\n")
            f.write(f"    {'  '.join(map(str, out_counts))}\n")
            
            if sel_dyn:
                f.write("Selective dynamics\n")
            f.write("Direct\n")
            
            for atom in atoms:
                c = atom['coord']
                line = f"    {c[0]:15.10f}  {c[1]:15.10f}  {c[2]:15.10f}"
                if sel_dyn:
                    line += f"  {'  '.join(atom['dyn'])}"
                if atom['comment']:
                    line += f"  {atom['comment']}"
                f.write(line + "\n")
                
        print(f"  [+] 成功！文件已输出为: {out_filename}\n")
    except Exception as e:
        print(f"  [-] 写入文件失败: {e}\n")

if __name__ == '__main__':
    run(None)