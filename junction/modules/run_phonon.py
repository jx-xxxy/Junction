import os
import shutil
import glob

# 就是这行 HELP 变量决定了菜单里的显示内容
HELP = "[201] 声子谱批量分发与运行 (Phonopy 扩胞处理)"

def run(args):
    print("="*60)
    print(" [201] 声子谱批量计算任务分发工具")
    print("="*60)

    # 1. 自动识别当前的 POSCAR-* 文件
    poscar_files = glob.glob("POSCAR-*")
    if not poscar_files:
        print("[-] 错误: 当前目录未找到任何 POSCAR-* 文件。")
        return
    
    poscar_files.sort()
    print(f"[+] 成功识别到 {len(poscar_files)} 个结构文件 ({poscar_files[0]} ... {poscar_files[-1]})")

    # 2. 检查 VASP 基础文件
    for base_file in ['INCAR', 'POTCAR', 'KPOINTS']:
        if not os.path.exists(base_file):
            print(f"[-] 错误: 当前目录缺少基础输入文件 '{base_file}'")
            return

    # 3. 让用户选择执行方式
    print("\n请选择任务执行方式:")
    print("  1) Slurm 队列提交 (sbatch)")
    print("  2) PBS 队列提交 (qsub)")
    print("  3) 当前节点前台运行 (mpirun)")
    choice = input("请输入选项 (1/2/3): ").strip()

    sub_file = ""
    sub_cmd = ""
    cores = "16"
    
    # 根据选择获取对应的脚本或参数
    if choice in ['1', '2']:
        sub_cmd = "sbatch" if choice == '1' else "qsub"
        
        # 自动寻址可能的提交脚本
        scripts = list(set(glob.glob("*.sh") + glob.glob("*.slurm") + glob.glob("*.pbs") + glob.glob("sub.*")))
        scripts = [f for f in scripts if os.path.isfile(f)]
        
        if scripts:
            print("\n发现以下可能的提交脚本:")
            for i, s in enumerate(scripts):
                print(f"  {i+1}) {s}")
            print("  0) 手动输入其他名称")
            
            sel = input("请选择 (默认 1): ").strip() or "1"
            if sel == '0':
                sub_file = input("请输入脚本精确名称: ").strip()
            else:
                try:
                    sub_file = scripts[int(sel)-1]
                except (ValueError, IndexError):
                    print("[-] 输入无效。")
                    return
        else:
            sub_file = input("\n当前目录未扫描到常规脚本，请输入提交脚本名称: ").strip()
            
        if not os.path.exists(sub_file):
            print(f"[-] 错误: 找不到指定的提交脚本 '{sub_file}'")
            return

    elif choice == '3':
        cores = input(f"\n请输入 mpirun 核心数 (默认 {cores}): ").strip() or cores
    else:
        print("[-] 无效选项，已退出。")
        return

    # 4. 执行批量分发
    print("\n[*] 开始批量处理...")
    for pf in poscar_files:
        suffix = pf.replace("POSCAR-", "")
        
        # 创建文件夹并拷贝文件
        os.makedirs(suffix, exist_ok=True)
        shutil.copy(pf, os.path.join(suffix, "POSCAR"))
        
        for base_file in ['INCAR', 'POTCAR', 'KPOINTS']:
            shutil.copy(base_file, os.path.join(suffix, base_file))

        # 进入文件夹执行命令
        cwd = os.getcwd()
        os.chdir(suffix)
        
        if choice in ['1', '2']:
            shutil.copy(os.path.join("..", sub_file), sub_file)
            print(f"  -> 正在提交 {suffix} 任务 ({sub_cmd} {sub_file}) ...")
            os.system(f"{sub_cmd} {sub_file}")
        elif choice == '3':
            print(f"  -> 正在运行 {suffix} (mpirun -n {cores}) ...")
            os.system(f"mpirun -n {cores} vasp_std > log")
            
        os.chdir(cwd)

    print("\n[+] 所有任务处理完毕！")