import argparse
from . import commands

def main():
    parser = argparse.ArgumentParser(description="Junction: 极简 VASP 脚本管理与部署工具")
    subparsers = parser.add_subparsers(title="子命令", dest="command")
    subparsers.required = True

    # 子命令: gen (生成提交脚本)
    parser_gen = subparsers.add_parser('gen', help="生成 PBS/Slurm 任务提交脚本")
    parser_gen.add_argument('-t', '--type', choices=['pbs', 'slurm'], default='slurm', help="集群系统类型 (默认: slurm)")
    parser_gen.add_argument('-n', '--nodes', type=int, default=1, help="节点数量")
    parser_gen.add_argument('-c', '--cores', type=int, default=32, help="单节点核数")
    parser_gen.set_defaults(func=commands.generate_job_script)

    # 子命令: get (提取数据)
    parser_get = subparsers.add_parser('get', help="提取 VASP 计算结果")
    parser_get.add_argument('target', choices=['energy', 'force'], help="要提取的物理量")
    parser_get.set_defaults(func=commands.extract_data)

    args = parser.parse_args()
    args.func(args)

if __name__ == '__main__':
    main()
