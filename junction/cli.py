#!/usr/bin/env python3
# PYTHON_ARGCOMPLETE_OK

import argparse
import importlib
import sys
import re
import ast
from pathlib import Path

# 尝试导入 argcomplete，如果没安装也不影响基础功能
try:
    import argcomplete
except ImportError:
    argcomplete = None

def _get_help_text_statically(file_path):
    """静态解析 Python 文件提取 HELP 变量，完全避免 import 操作带来的开销"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            tree = ast.parse(f.read())
            for node in tree.body:
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name) and target.id == 'HELP':
                            # 兼容 Python 3.8+ (Constant) 和 早期版本 (Str)
                            if hasattr(node.value, 'value'):
                                return node.value.value
                            elif hasattr(node.value, 's'):
                                return node.value.s
    except Exception:
        pass
    return None

def main():
    base_dir = Path(__file__).parent
    modules_dir = base_dir / 'modules'
    modules_info = []
    number_to_name = {}

    # 1. 动态扫描模块并提取序号 (支持多级子文件夹递归遍历)
    if modules_dir.exists() and modules_dir.is_dir():
        # rglob('*.py') 会扫描 modules 目录及其所有子目录下的 py 文件
        for script_path in modules_dir.rglob('*.py'):
            # 忽略所有文件夹自带的 __init__.py 
            if script_path.name == '__init__.py':
                continue
                
            # 生成带层级的模块名，例如将 modules/piezo/get_piezo.py 转化为 'piezo.get_piezo'
            rel_parts = script_path.relative_to(modules_dir).with_suffix('').parts
            script_name = ".".join(rel_parts)
            
            # 使用 AST 提取 HELP，不执行任何实际代码
            help_text = _get_help_text_statically(script_path)
            if not help_text:
                help_text = f"[{script_name}] 模块"
                
            modules_info.append((script_name, help_text))
            
            # 自动正则提取 [101] 中的数字建立映射字典
            match = re.search(r'\[(\d+)\]', help_text)
            if match:
                num = match.group(1)
                number_to_name[num] = script_name

    # ==========================================================
    # 2. 交互模式 (Vaspkit Style) - 如果只输入了 junction
    # ==========================================================
    if len(sys.argv) == 1:
        print("\n" + "="*60)
        # 强制按 [101]、[201] 等编号排序
        for name, help_text in sorted(modules_info, key=lambda x: x[1]):
            print(f"  {help_text}")
        print("="*60)
        print("  [0]   退出 / Exit\n")

        # 启动死循环等待输入
        while True:
            try:
                choice = input("------------>> 请输入需要运行的脚本序号: ").strip()
                if choice in ['0', 'q', 'quit', 'exit']:
                    print("已退出。")
                    sys.exit(0)
                
                if choice in number_to_name:
                    target_script_name = number_to_name[choice]
                    # 此时用户已确认选择，才真正执行 import (支持子文件夹的模块导入)
                    script_module = importlib.import_module(f"junction.modules.{target_script_name}")
                    
                    if hasattr(script_module, 'run'):
                        script_module.run(argparse.Namespace())
                    sys.exit(0)  # 执行完脚本后自动退出
                elif choice != "":
                    print("[-] 无效的序号，请重新输入。")
                    
            except (KeyboardInterrupt, EOFError):
                # 捕捉 Ctrl+C 或 Ctrl+D
                print("\n已退出。")
                sys.exit(0)

    # ==========================================================
    # 3. 快捷命令行模式 - 如果输入了如 junction 101 或 junction -h
    # ==========================================================
    if sys.argv[1] in number_to_name:
        sys.argv[1] = number_to_name[sys.argv[1]]

    # 构建参数解析器
    parser = argparse.ArgumentParser(add_help=False)
    subparsers = parser.add_subparsers(dest="command")
    
    for name, help_text in modules_info:
        script_parser = subparsers.add_parser(name)
        # 延迟绑定：仅记录目标模块名，不立刻 import
        script_parser.set_defaults(target_module_name=name)

    # 激活 Tab 自动补全
    if argcomplete:
        argcomplete.autocomplete(parser)

    # 拦截 -h / --help
    if sys.argv[1] in ['-h', '--help']:
        print("\n" + "="*60)
        for name, help_text in sorted(modules_info, key=lambda x: x[1]):
            print(f"  {help_text}")
        print("="*60)
        sys.exit(0)

    # 执行正常逻辑
    args, unknown = parser.parse_known_args()
    if args.command:
        # 解析出命令后，按需 import 目标脚本并执行
        script_module = importlib.import_module(f"junction.modules.{args.target_module_name}")
        if hasattr(script_module, 'run'):
            script_module.run(args)
    else:
        print(f"[-] 未知命令。")

if __name__ == '__main__':
    main()