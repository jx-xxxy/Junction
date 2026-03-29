import argparse
import importlib
import pkgutil
import sys
from pathlib import Path

def main():
    base_dir = Path(__file__).parent
    modules_dir = base_dir / 'modules'
    modules_info = []

    # 1. 动态扫描模块
    if modules_dir.exists() and modules_dir.is_dir():
        for _, script_name, _ in pkgutil.iter_modules([str(modules_dir)]):
            script_module = importlib.import_module(f"junction.modules.{script_name}")
            help_text = getattr(script_module, 'HELP', f"[{script_name}] 模块")
            modules_info.append((script_name, help_text, script_module))

    # 2. 绝对拦截：只要输入了 junction 或 junction -h，直接走这里的极简输出
    if len(sys.argv) == 1 or sys.argv[1] in ['-h', '--help']:
        print("\n" + "="*60)
        # 强制按 [101]、[102] 编号排序
        for name, help_text, _ in sorted(modules_info, key=lambda x: x[1]):
            print(f"  {name:<15} {help_text}")
        print("="*60)
        print(" 用法: junction <命令> (例如: junction get_piezo)\n")
        sys.exit(0)

    # 3. 如果敲了具体的命令 (如 junction get_piezo)，正常执行
    parser = argparse.ArgumentParser(add_help=False)
    subparsers = parser.add_subparsers(dest="command")
    
    for name, _, script_module in modules_info:
        script_parser = subparsers.add_parser(name)
        if hasattr(script_module, 'run'):
            script_parser.set_defaults(func=script_module.run)

    args, unknown = parser.parse_known_args()
    if args.command:
        args.func(args)
    else:
        print(f"[-] 未知命令。请输入 junction 查看可用列表。")

if __name__ == '__main__':
    main()