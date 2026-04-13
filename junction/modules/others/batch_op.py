import os
import glob
import subprocess

HELP = "[304] 批量镜像终端"

def run(args):
    print("="*65)
    print(" [304] 沉浸式批量镜像终端 (Batch Mirror Terminal)")
    print("="*65)
    
    # 1. 锁定目标文件夹
    pattern = input("\n[*] 请输入目标文件夹的通配符 (例如 N*, defect_*, 留空默认 */): ").strip()
    if not pattern:
        pattern = "*/"
        
    folders = sorted([f for f in glob.glob(pattern) if os.path.isdir(f)])
    
    if not folders:
        print(f"[-] 找不到匹配的文件夹: {pattern}")
        return
        
    print(f"\n[+] 成功锁定 {len(folders)} 个目标文件夹:")
    print("  " + ", ".join(folders))
    print("\n[!] 已进入镜像操作模式。你输入的任何命令都会在上述所有文件夹中依次执行。")
    print("    (输入 'exit', 'quit' 或 'q' 退出镜像模式)")
    
    base_dir = os.getcwd()
    
    # 2. 开启沉浸式命令循环
    while True:
        try:
            cmd = input(f"\n[镜像终端: {len(folders)} 目录] >> ").strip()
            
            # 退出机制
            if cmd.lower() in ['exit', 'quit', 'q']:
                print("[-] 已退出镜像终端。")
                break
            if not cmd:
                continue
                
            # 执行阶段
            success_count = 0
            for folder in folders:
                print(f" ---> [{folder}]")
                os.chdir(folder)
                try:
                    # capture_output 捕获标准输出和错误，避免终端被杂乱信息刷屏
                    result = subprocess.run(cmd, shell=True, text=True, capture_output=True)
                    
                    if result.stdout:
                        # 缩进打印输出内容，保持整洁
                        for line in result.stdout.strip().split('\n'):
                            print(f"      {line}")
                    if result.stderr:
                        for line in result.stderr.strip().split('\n'):
                            print(f"      [错误/警告]: {line}")
                            
                    if result.returncode == 0:
                        success_count += 1
                except Exception as e:
                    print(f"      [系统报错]: {e}")
                finally:
                    # 确保切回主目录
                    os.chdir(base_dir)
                    
            print(f"  => [统计] 成功执行: {success_count}/{len(folders)}")
            
        except (KeyboardInterrupt, EOFError):
            print("\n[-] 已退出镜像终端。")
            break