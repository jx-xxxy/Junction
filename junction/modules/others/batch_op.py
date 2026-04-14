import os
import glob
import subprocess
import re
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import box

# ==========================================
# 路径补全增强
# ==========================================
try:
    import readline
    def path_completer(text, state):
        text = os.path.expanduser(text)
        matches = glob.glob(text + '*')
        if state < len(matches):
            match = matches[state]
            if os.path.isdir(match): match += os.sep
            return match
        return None
    readline.set_completer_delims(' \t\n;')
    readline.parse_and_bind("tab: complete")
    readline.set_completer(path_completer)
except ImportError:
    pass

HELP = "[304] 高通量批量工作"

def wrap_bash_cmd(raw_cmd):
    """
    黑魔法：强制加载 bashrc 并开启 alias 扩展，
    解决 Python subprocess 无法识别 ll, sbatch 等别名的问题。
    """
    return f"source ~/.bashrc 2>/dev/null; shopt -s expand_aliases 2>/dev/null; {raw_cmd}"

def extract_piezo_oneliner(folder):
    """提取 e_ij 矩阵并压缩为一行"""
    outcar = os.path.join(folder, "OUTCAR")
    if not os.path.exists(outcar): return "[red]Missing[/red]"
    try:
        with open(outcar, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        pattern = r"PIEZOELECTRIC TENSOR\s+\(C/m\^2\)\s+XX\s+YY\s+ZZ\s+XY\s+YZ\s+ZX\s+-+\s+x\s+([ \d\.-]+)\s+y\s+([ \d\.-]+)\s+z\s+([ \d\.-]+)"
        match = re.search(pattern, content)
        if match:
            return " | ".join([match.group(i).strip() for i in (1, 2, 3)])
        return "[dim]Not Found[/dim]"
    except: return "[red]Error[/red]"

def run(args):
    console = Console()
    console.print("\n[bold magenta]=== [304] Junction 高通量批量工作站 ===[/bold magenta]", justify="center")
    
    # 1. 初始锁定
    print("\n[*] 请锁定根目标路径 (支持 Tab, 示例: N*): ", end="", flush=True)
    pattern = input().strip() or "*/"
    base_folders = sorted([f for f in glob.glob(pattern) if os.path.isdir(f)])
    
    if not base_folders:
        console.print(f"[red][-] 找不到路径: {pattern}[/red]")
        return
        
    console.print(f"\n[green]已锁定 {len(base_folders)} 个位置。[/green] 输入 'help' 查看说明。")
    
    # 状态机：记录当前的虚拟子目录
    sub_dir = "" 
    original_cwd = os.getcwd()

    # 2. 沉浸式命令循环
    while True:
        try:
            # 动态显示当前处于哪个子层级
            display_path = f"/{sub_dir}" if sub_dir else "/"
            # 修复 Rich 解析冲突：使用 \\[ 和 \\] 转义，防止 [/] 被误认为关闭标签
            prompt = f"\n[bold green]Station[/bold green] [dim]({len(base_folders)} dirs)[/dim] [bold cyan]\\[{display_path}\\][/bold cyan] > "
            cmd = console.input(prompt).strip()
            
            if cmd.lower() in ['q', 'exit']: break
            if not cmd: continue

            # ==========================================
            # 内部指令拦截区
            # ==========================================
            if cmd.lower() == 'help':
                console.print("\n[bold cyan]工作站指令说明:[/bold cyan]")
                console.print("  [white]cd <目录>[/white]     : 深入/退出子目录 (例如 cd piz_dfpt, cd ..)")
                console.print("  [white]任意普通命令[/white]   : 镜像模式执行，完美支持 junction、vi 和 bash alias")
                console.print("  [white]:命令[/white]        : 表格模式提取结果 (例如 :grep TOTEN OUTCAR)")
                console.print("  [white]ee[/white]           : 快速提取当前目录下的 e_ij 矩阵")
                console.print("  [white]q[/white]            : 退出")
                continue

            if cmd.lower() == 'ee':
                table = Table(title=f"批量提取 e_ij (位于 {display_path})", box=box.ROUNDED)
                table.add_column("路径", style="cyan")
                table.add_column("e_ij 矩阵 (x | y | z)")
                for f in base_folders:
                    target_dir = os.path.join(f, sub_dir)
                    table.add_row(target_dir, extract_piezo_oneliner(target_dir))
                console.print(table)
                continue

            # --- 虚拟 CD 逻辑 ---
            if cmd.startswith("cd "):
                target = cmd[3:].strip()
                if target == "/":
                    sub_dir = ""
                elif target == "..":
                    sub_dir = os.path.dirname(sub_dir)
                else:
                    # 合并路径并清理冗余的 . 或 /
                    sub_dir = os.path.normpath(os.path.join(sub_dir, target))
                    if sub_dir == ".": sub_dir = ""
                continue

            # ==========================================
            # 核心执行区
            # ==========================================
            
            # --- 表格模式 (静默提取，带 alias 支持) ---
            if cmd.startswith(":"):
                actual_cmd = wrap_bash_cmd(cmd[1:])
                table = Table(title=f"\n[bold blue]提取结果: {cmd[1:]}[/bold blue]", box=box.SIMPLE_HEAD, expand=True)
                table.add_column(f"当前路径 ({display_path})", style="dim", no_wrap=True)
                table.add_column("结果")
                
                for folder in base_folders:
                    target_dir = os.path.join(folder, sub_dir)
                    if not os.path.isdir(target_dir):
                        table.add_row(target_dir, "[red]目录不存在[/red]")
                        continue
                        
                    os.chdir(target_dir)
                    try:
                        result = subprocess.run(actual_cmd, shell=True, executable='/bin/bash', text=True, capture_output=True, timeout=10)
                        output = result.stdout.strip().split('\n')[-1] if result.stdout.strip() else "[dim]None[/dim]"
                        if result.returncode != 0 and result.stderr:
                            output = f"[red]Error[/red]"
                    except Exception as e: 
                        output = f"[red]Exception: {e}[/red]"
                    finally: 
                        os.chdir(original_cwd)
                    table.add_row(target_dir, output)
                console.print(table)
                
            # --- 镜像模式 (不捕获输出，完美支持 junction 等交互式输入，带 alias) ---
            else:
                actual_cmd = wrap_bash_cmd(cmd)
                for folder in base_folders:
                    target_dir = os.path.join(folder, sub_dir)
                    console.print(f"\n[bold cyan]▶ {target_dir}[/bold cyan]")
                    
                    if not os.path.isdir(target_dir):
                        console.print("[red]  [-] 该子目录不存在，跳过。[/red]")
                        continue
                        
                    os.chdir(target_dir)
                    try:
                        # 重点：不使用 capture_output，允许直接与控制台交互
                        subprocess.run(actual_cmd, shell=True, executable='/bin/bash')
                    except Exception as e:
                        console.print(f"[red]  [-] 执行异常: {e}[/red]")
                    finally:
                        os.chdir(original_cwd)

        except (KeyboardInterrupt, EOFError): 
            console.print("\n[yellow][-] 已退出镜像模式。[/yellow]")
            break