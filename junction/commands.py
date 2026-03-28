import os

def generate_job_script(args):
    filename = f"job.{args.type}"
    print(f"[*] 正在生成 {args.type.upper()} 脚本: {filename} (节点:{args.nodes}, 核数:{args.cores})...")
    
    if args.type == 'slurm':
        content = f"""#!/bin/bash
#SBATCH -J junction_job
#SBATCH -N {args.nodes}
#SBATCH -n {args.nodes * args.cores}
#SBATCH -p compute

mpirun -np {args.nodes * args.cores} vasp_std
"""
    else:
        content = f"""#!/bin/bash
#PBS -N junction_job
#PBS -l nodes={args.nodes}:ppn={args.cores}
#PBS -q batch

cd $PBS_O_WORKDIR
mpirun -np {args.nodes * args.cores} vasp_std
"""
    
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(content)
    print("[+] 生成完毕！")

def extract_data(args):
    if args.target == 'energy':
        print("[*] 正在从 OSZICAR 提取最后一步能量...")
        if os.path.exists("OSZICAR"):
            os.system("grep 'F=' OSZICAR | tail -n 1")
        else:
            print("[-] 错误: 当前目录下未找到 OSZICAR 文件。")
            
    elif args.target == 'force':
        print("[*] 提取受力的逻辑待完善 (需解析 OUTCAR)。")
