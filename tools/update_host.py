import os
import time
import platform
import shutil
import subprocess
import requests
import tempfile

# 主 hosts 源（GitHub 加速）
hosts_url = "https://raw.hellogithub.com/hosts"

# Notion 专用 hosts 源（动态获取，替代原 CUSTOM_HOSTS_HEAD 硬编码）
notion_hosts_url = "https://hosts.notionfaster.org"

# Notion hosts 只读取前 N 行
NOTION_HOSTS_MAX_LINES = 3


def get_hosts_path():
    """根据操作系统返回hosts文件路径"""
    system = platform.system()
    if system == "Windows":
        return r"C:\Windows\System32\drivers\etc\hosts"
    elif system == "Darwin":  # macOS
        return "/etc/hosts"
    else:
        raise OSError(f"不支持的操作系统: {system}")


def backup_hosts(hosts_path):
    """备份hosts文件"""
    backup_path = f"{hosts_path}.backup.{time.strftime('%Y%m%d%H%M%S')}"
    try:
        shutil.copy2(hosts_path, backup_path)
        print(f"已备份原有hosts文件到: {backup_path}")
        return True
    except Exception as e:
        print(f"备份hosts文件失败: {str(e)}")
        return False


def download_hosts_tempfile(url):
    """下载hosts文件到临时目录，返回文件路径"""
    try:
        # 将Gitee的blob地址转换为raw地址
        raw_url = url.replace("blob", "raw")
        print(f"正在从原始地址下载: {raw_url}")

        response = requests.get(raw_url, timeout=10)
        response.raise_for_status()

        # 创建临时文件
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", delete=False, suffix=".hosts"
        ) as temp_file:
            temp_file.write(response.text.strip())
            temp_path = temp_file.name
            print(f"临时文件已保存到: {temp_path}")

        return temp_path

    except Exception as e:
        print(f"下载hosts失败: {str(e)}")
        return None


def read_temp_hosts(temp_path):
    """读取临时hosts文件内容"""
    try:
        with open(temp_path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        print(f"读取临时文件失败: {str(e)}")
        return None


def delete_temp_file(temp_path):
    """删除临时文件"""
    try:
        if os.path.exists(temp_path):
            os.remove(temp_path)
            print(f"临时文件已删除: {temp_path}")
    except Exception as e:
        print(f"删除临时文件失败: {str(e)}")


def fetch_notion_hosts():
    """动态获取 Notion hosts 内容（只取前 NOTION_HOSTS_MAX_LINES 行有效条目）。

    失败时返回空字符串（不阻断主流程，降级为只更新主 hosts）。
    """
    try:
        print(f"正在获取 Notion hosts: {notion_hosts_url}")
        response = requests.get(notion_hosts_url, timeout=10)
        response.raise_for_status()

        # 清理空行并只保留前 N 条有效条目
        lines = [ln.strip() for ln in response.text.splitlines() if ln.strip()]
        if not lines:
            print("Notion hosts 内容为空，本次跳过追加")
            return ""

        selected = lines[:NOTION_HOSTS_MAX_LINES]
        content = (
            f"# pm \n125.71.32.28   pm.shudaolink.com \n\n# notion (from hosts.notionfaster.org)\n"
            + "\n".join(selected)
            + "\n"
        )
        print(f"Notion hosts 获取成功，取前 {len(selected)} 条: {selected}")
        return content
    except Exception as e:
        print(f"获取 Notion hosts 失败: {str(e)}，本次跳过追加")
        return ""


def update_hosts(hosts_path, new_content):
    """用新内容覆盖hosts文件"""
    try:
        with open(hosts_path, "w", encoding="utf-8") as f:
            f.write(new_content)
        print("hosts文件更新成功")
        return True
    except PermissionError:
        print("权限不足，请以管理员身份运行脚本（Windows）或使用sudo（macOS）")
        return False
    except Exception as e:
        print(f"更新hosts文件失败: {str(e)}")
        return False


def flush_dns(system):
    if system == "Windows":
        # Windows 刷新 DNS 缓存命令
        subprocess.run(["ipconfig", "/flushdns"], check=True)
        print("Windows DNS 缓存已刷新")
    elif system == "Darwin":  # macOS
        # macOS 刷新 DNS 缓存命令
        subprocess.run(["sudo", "killall", "-HUP", "mDNSResponder"], check=True)
        print("macOS DNS 缓存已刷新")
    else:
        print(f"不支持的操作系统: {system}")


def main():
    print(f"准备从以下URL更新hosts: {hosts_url}")

    # 下载主 hosts 到临时文件
    temp_path = download_hosts_tempfile(hosts_url)
    if not temp_path:
        print("获取hosts内容失败，更新中止")
        return

    # 读取临时文件内容
    new_hosts_content = read_temp_hosts(temp_path)
    if not new_hosts_content:
        delete_temp_file(temp_path)
        return

    # 动态获取 Notion hosts（只取前 3 行，失败则降级为空）
    notion_content = fetch_notion_hosts()

    # 拼接：Notion 放最前（同名域名优先命中），主内容在后
    if notion_content:
        net_hosts_content = notion_content + "\n" + new_hosts_content + "\n"
    else:
        net_hosts_content = new_hosts_content + "\n"

    system_name = platform.system()
    # 获取系统信息和hosts路径
    try:
        print(f"检测到操作系统: {system_name}")
        hosts_path = get_hosts_path()
        print(f"hosts文件路径: {hosts_path}")
    except OSError as e:
        print(e)
        delete_temp_file(temp_path)
        return

    # 备份原有hosts文件
    if not backup_hosts(hosts_path):
        print("备份失败，是否继续更新？(y/n)")
        if input().lower() != "y":
            delete_temp_file(temp_path)
            return

    # 更新hosts文件
    update_success = update_hosts(hosts_path, net_hosts_content)

    # 无论成功与否都删除临时文件
    delete_temp_file(temp_path)

    # 更新成功后刷新DNS
    if update_success:
        flush_dns(system_name)


if __name__ == "__main__":
    main()
