import os

HELP = "[301] 生成集群任务提交脚本 (Slurm/PBS)"

def run(args):
    print("="*60)
    print(" [301] 集群任务提交脚本生成工具")
    print("="*60)

    print("\n请选择你的集群系统:")
    print("  1) Slurm 队列 (生成 sub.vasp)")
    print("  2) PBS 队列   (生成 vasp.6.3.1.job)")
    choice = input("请输入选项 (1/2): ").strip()

    if choice not in ['1', '2']:
        print("[-] 选项无效，已退出。")
        return

    # 获取节点和核数信息
    nodes = input("请输入节点数 (Nodes, 默认 1): ").strip() or "1"
    ppn = input("请输入单节点核数 (Cores per node, 默认 32): ").strip() or "32"
    
    try:
        total_cores = int(nodes) * int(ppn)
    except ValueError:
        print("[-] 错误：节点数和核数必须为整数。")
        return

    if choice == '1':
        filename = "sub.vasp"
        content = f"""#!/bin/bash
#SBATCH -n {total_cores}
#SBATCH -N {nodes}

# 打印任务信息
echo "Starting job $SLURM_JOB_ID at " `date`
echo "SLURM_SUBMIT_DIR is $SLURM_SUBMIT_DIR"
echo "Running on nodes: $SLURM_NODELIST"

# 执行任务
## 载入vasp
module load VASP
mpirun vasp_std > vasp.out 2>vasp.err

# 任务结束
echo "Job $SLURM_JOB_ID done at " `date`
"""

    else:
        filename = "vasp.6.3.1.job"
        job_name = input("请输入任务名 (默认 sevenel): ").strip() or "sevenel"
        content = f"""#!/bin/bash
#PBS -N {job_name}
#PBS -S /bin/bash
#PBS -j oe
#PBS -m e
#PBS -l walltime=240:00:00,nodes={nodes}:ppn={ppn}
ulimit -s unlimited

##################################################################
# environment variable setup
##################################################################
##################################################################
export I_MPI_SHM_LMT=shm

source /opt/intel/parallel_studio_xe_2018/psxevars.sh
export LD_LIBRARY_PATH=/data2/lizq/software/dftd4/dftd4/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH

#printenv                       # uncomment to see all environment variables
#set -x                         # uncomment to get all commands echo'ed

cat $PBS_NODEFILE               # this file contains the nodes that were
                                # allocated for your job if you use MPI or PVM

# Here the real job starts
#
echo "#--- Job started at `date`"

# accessible
cd $PBS_O_WORKDIR 
mpirun -np {total_cores} --bind-to core  ~/software/vasp.6.3.1/bin/vasp_std |date.sh > log
echo "#--- Job ended at `date`"
"""

    with open(filename, 'w', encoding='utf-8') as f:
        f.write(content)
        
    print(f"\n[+] 成功生成脚本: {filename}")
    print(f"    (配置 -> 节点数: {nodes}, 总核数: {total_cores})")
    