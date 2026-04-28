"""
脚本核心功能：对有相似文件夹名的文件夹内容批量进行一模一样的操作
注意点：使用的时候加, 才会批量运行，进入更深一层目录只要cd就行了，不需要加,。
"""
import os
import glob
import subprocess
import tempfile

# ==========================================
# 路径补全增强 (仅用于启动时锁定目录)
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

HELP = "[304] 高通量批量工作 (bash领头版本)"

def run(args):
    # 使用标准 ANSI 转义码替代 rich 库进行颜色渲染
    print("\n\033[1;35m=== [304] Junction 高通量分发路由 (领头羊模式) ===\033[0m")
    
    # 1. 初始锁定
    print("\n[*] 请锁定根目标路径 (支持 Tab, 示例: N*): ", end="", flush=True)
    pattern = input().strip() or "*/"
    
    # 获取绝对路径列表
    base_folders = sorted([os.path.abspath(f) for f in glob.glob(pattern) if os.path.isdir(f)])
    
    if not base_folders:
        print(f"\033[31m[-] 找不到路径: {pattern}\033[0m")
        return
        
    print(f"\n\033[32m已锁定 {len(base_folders)} 个位置。\033[0m")
    
    # 将 Python 列表转为 Bash 数组字符串
    dirs_str = " ".join([f'"{f}"' for f in base_folders])
    # 提取第一个文件夹作为“领头羊”
    lead_dir = base_folders[0]
    
    # 2. 编写动态的 Bash 初始化脚本
    bash_init_content = f"""
    # 开启别名扩展功能
    shopt -s expand_aliases 2>/dev/null
    
    # 【修复无色输出】：手动注入彩色别名 (弥补切断 ~/.bashrc 带来的黑白输出)
    alias ls='ls --color=auto'
    alias grep='grep --color=auto'
    
    # 定义目标目录数组和领头羊目录
    TARGET_DIRS=({dirs_str})
    LEAD_DIR="{lead_dir}"
    
    # 核心宏指令：逗号前缀，触发镜像同步
    function ,() {{
        if [ $# -eq 0 ]; then
            echo -e "\\033[31m[-] 请在逗号后输入要执行的命令 (例: , ls -l)\\033[0m"
            return
        fi
        
        # 动态计算当前所处的“相对深度”
        CURRENT_DIR="$PWD"
        if [[ "$CURRENT_DIR" == "$LEAD_DIR"* ]]; then
            # 提取出相对路径 (例如 /piz_dfpt)
            REL_PATH="${{CURRENT_DIR#$LEAD_DIR}}"
        else
            echo -e "\\033[33m[!] 警告: 你已离开领头羊目录，将默认在所有根目录下执行。\\033[0m"
            REL_PATH=""
        fi
        
        for d in "${{TARGET_DIRS[@]}}"; do
            TARGET_SUB_DIR="$d$REL_PATH"
            DIR_NAME=$(basename "$d")
            
            echo -e "\\n\\033[1;36m▶ $DIR_NAME$REL_PATH\\033[0m"
            
            if [ ! -d "$TARGET_SUB_DIR" ]; then
                echo -e "\\033[31m  [-] 该深度目录不存在，跳过。\\033[0m"
                continue
            fi
            
            # 在子 Shell 中进入对应的深度并执行命令
            (cd "$TARGET_SUB_DIR" && eval "$@")
        done
    }}
    
    # 【核心魔法】：启动后，强制将用户拉入第一个文件夹 (领头羊)
    cd "$LEAD_DIR"
    
    # 定制专属的命令提示符 (PS1)，显示当前领头羊名字
    LEAD_NAME=$(basename "$LEAD_DIR")
    export PS1="\\[\\033[1;32m\\][Router($LEAD_NAME)]\\[\\033[0m\\] \\w $ "
    
    # 打印给用户的操作指引
    clear
    echo -e "\\n\\033[1;35m=== 🚀 领头羊映射模式已激活 ===\\033[0m"
    echo -e "已强制进入领头羊目录 \\033[1;36m$LEAD_NAME\\033[0m。\\033[1;32m此时 Tab 补全和颜色已达 100% 原生状态\\033[0m。"
    echo -e "------------------------------------------------------------------"
    echo -e "💡 【使用方法】:"
    echo -e "   [任意穿梭] 像平时一样自由地 \\033[1;33mcd\\033[0m (例如 cd piz_dfpt，享受完美的 Tab 补全)。"
    echo -e "   [镜像施法] 输入 \\033[1;33m, <命令>\\033[0m 即可把你当前的命令**同步**到其它平行目录执行！"
    echo -e "      示例 1: 在当前层级查看所有 -> \\033[1;33m, ls\\033[0m"
    echo -e "      示例 2: 在当前层级跑任务   -> \\033[1;33m, \\"junction 101 <<< 'y'\\"\\033[0m"
    echo -e "------------------------------------------------------------------"
    echo -e "退出当前工作站请按 \\033[1;37mCtrl+D\\033[0m 或输入 \\033[1;37mexit\\033[0m。\\n"
    """
    
    # 3. 将初始化脚本当作配置文件，拉起真实的 Bash 进程
    fd, temp_path = tempfile.mkstemp(suffix=".sh", prefix="junc_router_")
    with open(fd, 'w', encoding='utf-8') as f:
        f.write(bash_init_content)
        
    try:
        subprocess.run(['bash', '--init-file', temp_path])
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)
            
    print("\n\033[33m[-] 已退出高通量工作站，返回主环境。\033[0m")