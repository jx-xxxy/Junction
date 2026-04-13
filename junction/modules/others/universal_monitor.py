import os
import glob
import subprocess
import re
from rich.console import Console
from rich.table import Table
from rich import box

# ==========================================
# 尝试激活终端的 Tab 键路径自动补全功能
# ==========================================
try:
    import readline
    def path_completer(text, state):
        """路径自动补全器"""
        text = os.path.expanduser(text)
        # 支持通配符补全
        matches = glob.glob(text + '*')
        if state < len(matches):
            match = matches[state]
            if os.path.isdir(match):
                match += os.sep
            return match
        return None

    # 设置补全分隔符并绑定 Tab
    readline.set_completer_delims(' \t\n;')
    readline.parse_and_bind("tab: complete")
    readline.set_completer(path_completer)
except ImportError:
    pass # Windows 原生环境可能缺少 readline

HELP = "[305] 通用彩色巡检与提取 (支持子文件夹与路径补全)"

# 定义常用 VASP 数据的提取预设
PRESETS = {
    "1": ("能量 (TOTEN)", "grep 'free  energy' OUTCAR | tail -1"),
    "2": ("收敛步数 (Steps)", "grep 'iteration' OSZICAR | tail -1"),
    "3": ("最大受力 (Force)", "grep 'FORCES: max' OUTCAR | tail -1"),
    "4": ("压电张量 (e_ij total)", "INTERNAL_PIEZO"),
}

def get_color_style(text):
    text_lower = text.lower()
    if any(k in text_lower for k in ["done", "✅", "success", "converged"]): return "green"
    if any(k in text_lower for k in ["run", "🔄", "step", "f="]): return "cyan"
    if any(k in text_lower for k in ["error", "❌", "failed", "⚠️", "missing", "not found"]): return "bold red"
    return "white"

def extract_piezo_total(folder):
    """从指定文件夹提取 e_ij 总张量"""
    outcar = os.path.join(folder, "OUTCAR")
    if not os.path.exists(outcar): 
        return "[red]OUTCAR Missing[/red]"
    
    try:
        with open(outcar, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        
        # 寻找总张量部分（包括电子和离子贡献之和）
        pattern = r"PIEZOELECTRIC TENSOR\s+\(C/m\^2\)\s+XX\s+YY\s+ZZ\s+XY\s+YZ\s+ZX\s+-+\s+x\s+([ \d\.-]+)\s+y\s+([ \d\.-]+)\s+z\s+([ \d\.-]+)"
        match = re.search(pattern, content)
        if match:
            rows = [match.group(i).strip() for i in (1, 2, 3)]
            return " | ".join(rows)
            
        return "Not Found (Check LEPSILON=.T.)"
    except Exception as e:
        return f"Error: {str(e)}"

def run(args):
    console = Console()
    console.print("\n[bold magenta]=== [305] 通用数据提取器 (支持路径补全) ===[/bold magenta]", justify="center")
    
    # 1. 选择模式
    console.print("\n[bold cyan]常用提取预设:[/bold cyan]")
    for k, v in PRESETS.items():
        console.print(f"  ({k}) {v[0]}")
    console.print("  (c) 自定义终端命令 (Custom Command)")
    
    choice = console.input("\n[*] 请选择提取模式 (默认 1): ").strip() or "1"
    
    if choice == 'c':
        cmd = console.input("[*] 请输入自定义提取命令: ").strip()
    elif choice in PRESETS:
        cmd = PRESETS[choice][1]
    else:
        console.print("[red]无效选择。[/red]")
        return

    # 2. 文件夹锁定 (支持 Tab 补全)
    # 注意：在某些环境下 console.input 可能无法触发 readline 补全，此处使用原生的 input
    print("\n[*] 请输入目标路径通配符 (支持 Tab 补全, 例如 N*/piz_dfpt): ", end="", flush=True)
    pattern = input().strip() or "*/"
    
    folders = sorted([f for f in glob.glob(pattern) if os.path.isdir(f)])
    
    if not folders:
        console.print(f"[red][-] 找不到目录: {pattern}[/red]")
        return

    # 3. 创建表格
    table = Table(
        title=f"\n[bold blue]批量提取结果: {cmd if choice == 'c' else PRESETS[choice][0]}[/bold blue]", 
        box=box.SIMPLE_HEAD,
        expand=True
    )
    table.add_column("路径 (Path)", style="dim", no_wrap=True)
    table.add_column("提取内容")

    base_dir = os.getcwd()

    # 4. 执行
    with console.status("[bold yellow]正在提取数据...[/bold yellow]"):
        for folder in folders:
            # 记录相对路径作为标识
            display_path = folder.rstrip('/\\')
            
            if choice == "4": # 压电特殊处理
                output = extract_piezo_total(folder)
            else:
                if os.path.exists(folder):
                    os.chdir(folder)
                    try:
                        result = subprocess.run(cmd, shell=True, text=True, capture_output=True, timeout=5)
                        lines = [l.strip() for l in result.stdout.split('\n') if l.strip()]
                        output = lines[-1] if lines else "[dim]None[/dim]"
                    except Exception:
                        output = "[red]Error[/red]"
                    finally:
                        os.chdir(base_dir)
                else:
                    output = "[red]Path invalid[/red]"

            color = get_color_style(output)
            # 如果 output 已经包含 Rich 标签，则不重复加颜色
            row_content = f"[{color}]{output}[/{color}]" if "[" not in output else output
            table.add_row(display_path, row_content)

    console.print(table)
    console.print(f"\n[dim]扫描完成: 共 {len(folders)} 个位置[/dim]\n")