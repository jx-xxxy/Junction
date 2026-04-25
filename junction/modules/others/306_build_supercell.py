#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import numpy as np

HELP = "[306] 构建超胞 (POSCAR)"

def setup_tab_complete():
    """激活原生的 Tab 键路径补全功能"""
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

def run(args):
    print("\n" + "="*60)
    print("  启动模块 [306] - POSCAR 超胞构建工具 (无损保留注释版)")
    print("="*60)

    setup_tab_complete()
    
    # 1. 交互式获取输入文件名
    filename = input("  请输入原胞 POSCAR 文件路径 (支持 Tab) [默认: POSCAR]: ").strip()
    if not filename:
        filename = "POSCAR"
        
    if not os.path.exists(filename):
        print(f"  [-] 错误: 文件 '{filename}' 不存在。")
        return

    # 2. 交互式获取扩胞维度
    print("\n  💡 提示: 请输入 x y z 三个方向的扩胞倍数，用空格隔开。例如 2 1 1")
    dim_str = input("  请输入扩胞矩阵 [默认: 2 2 2]: ").strip()
    if not dim_str:
        dim_str = "2 2 2"
        
    try:
        dims = [int(x) for x in dim_str.split()]
        if len(dims) != 3 or any(d < 1 for d in dims):
            raise ValueError
        nx, ny, nz = dims
    except ValueError:
        print("  [-] 错误: 扩胞倍数必须是三个正整数 (如 2 2 2)。")
        return

    # 3. 交互式获取输出文件名
    default_out = f"{filename}_{nx}x{ny}x{nz}" if "POSCAR" not in filename.upper() else filename.replace("POSCAR", f"POSCAR_{nx}x{ny}x{nz}")
    out_filename = input(f"\n  请输入输出文件名 [默认: {default_out}]: ").strip()
    if not out_filename:
        out_filename = default_out

    # 4. 底层原生解析 POSCAR 文件，保护所有注释信息
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            lines = [l.strip() for l in f.readlines()]
            
        title = lines[0]
        scale = float(lines[1])
        # 读取原始晶格矢量
        lattice = np.array([[float(x) for x in lines[i].split()] for i in range(2, 5)])
        
        # 严格保留原有元素名称及顺序
        element_names = lines[5].split()
        counts = [int(x) for x in lines[6].split()]
        start_idx = 7
        
        sel_dyn = False
        if lines[start_idx].lower().startswith('s'):
            sel_dyn = True
            start_idx += 1
            
        is_direct = lines[start_idx].lower().startswith('d')
        
        # 读取原子并按原有顺序保存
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

    # 如果是笛卡尔坐标，先转为分数坐标，以便于计算超胞
    if not is_direct:
        inv_lattice = np.linalg.inv(lattice)
        for atom in atoms:
            atom['coord'] = atom['coord'] @ inv_lattice

    # 5. 计算新晶格矢量 (仅改变长度，绝不改变方向、绝不产生置换)
    print(f"\n  [*] 正在构建 {nx}x{ny}x{nz} 超胞...")
    new_lattice = np.zeros((3, 3))
    new_lattice[0] = lattice[0] * nx
    new_lattice[1] = lattice[1] * ny
    new_lattice[2] = lattice[2] * nz

    # 6. 生成超胞原子坐标，并完美继承注释
    new_atoms = []
    new_counts = []
    
    # 严格按照原文件的元素块顺序生成
    for el, count in zip(element_names, counts):
        # 过滤出当前元素的原子
        el_atoms = [a for a in atoms if a['element'] == el]
        
        # 对该元素的每一个原子，进行超胞平移复制
        # 这样能保证超胞中同一种元素依然聚集在一起，且保留各自的 Wyckoff / 编号特征
        atom_counter = 0
        for atom in el_atoms:
            u, v, w = atom['coord']
            # 按三维空间网格进行平移复制
            for i in range(nx):
                for j in range(ny):
                    for k in range(nz):
                        # 超胞内的新分数坐标计算公式：(旧坐标 + 平移量) / 扩胞倍数
                        new_u = (u + i) / nx
                        new_v = (v + j) / ny
                        new_w = (w + k) / nz
                        
                        new_atoms.append({
                            'element': el,
                            'coord': np.array([new_u, new_v, new_w]) % 1.0,
                            'dyn': atom['dyn'],
                            'comment': atom['comment']  # 100% 无损复制原有注释 (包括 N1, Ta, Wyckoff 等)
                        })
                        atom_counter += 1
        new_counts.append(atom_counter)

    # 7. 写入输出文件
    try:
        with open(out_filename, 'w', encoding='utf-8') as f:
            f.write(f"{title} - Supercell {nx}x{ny}x{nz}\n")
            f.write(f"    {scale:12.8f}\n")
            
            # 写入扩大的基矢
            for vec in new_lattice:
                f.write(f"    {vec[0]:15.10f}  {vec[1]:15.10f}  {vec[2]:15.10f}\n")
            
            # 严格按照原顺序写入元素名称及扩大后的数量
            f.write(f"    {'  '.join(element_names)}\n")
            f.write(f"    {'  '.join(map(str, new_counts))}\n")
            
            if sel_dyn:
                f.write("Selective dynamics\n")
            f.write("Direct\n")
            
            # 写入坐标和标签
            for atom in new_atoms:
                c = atom['coord']
                line = f"    {c[0]:15.10f}  {c[1]:15.10f}  {c[2]:15.10f}"
                if sel_dyn:
                    line += f"  {'  '.join(atom['dyn'])}"
                if atom['comment']:
                    line += f"  {atom['comment']}"
                f.write(line + "\n")
                
        print(f"  [+] 超胞构建成功！结构已保存至: {out_filename}\n")
    except Exception as e:
        print(f"  [-] 写入文件失败: {e}\n")

if __name__ == '__main__':
    run(None)