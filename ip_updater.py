#!/usr/bin/env python3
import os
import sys
import time
import json
import subprocess
from typing import List, Tuple, Dict, Optional

import requests

IP_FILE_PATH = os.getenv("IP_FILE_PATH", "/app/IP.txt")
CF_API_TOKEN = os.getenv("CF_API_TOKEN")
CF_ZONE_ID = os.getenv("CF_ZONE_ID")
CF_RECORD_NAME = os.getenv("CF_RECORD_NAME", "cdn.xxxxx.xyz")
CF_SHOULD_PROXY = os.getenv("CF_PROXIED", "false").lower() == "true"
CF_TTL = int(os.getenv("CF_TTL", "1"))

# Telegram 可选
TG_BOT_TOKEN = os.getenv("TG_BOT_TOKEN")
TG_CHAT_ID = os.getenv("TG_CHAT_ID")
TG_HOST = os.getenv("TG_HOST")  
TG_ENABLE = bool(TG_BOT_TOKEN and TG_CHAT_ID)

LOG_PREFIX = "[CF-DNS-自动更新]"


def log(msg: str):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"{LOG_PREFIX} {ts} {msg}", flush=True)


def require_env():
    missing = []
    for key in ["CF_API_TOKEN", "CF_ZONE_ID", "CF_RECORD_NAME"]:
        if not globals()[key]:
            missing.append(key)
    if missing:
        log(f"错误：缺少必需的Cloudflare环境变量: {', '.join(missing)}。程序中止。")
        sys.exit(1)


def read_ips(path: str) -> List[str]:
    ips = []
    if not os.path.exists(path):
        log(f"错误：IP文件未找到: {path}")
        return ips
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            ip = line.split(":")[0]
            if validate_ipv4(ip):
                ips.append(ip)
    return ips


def validate_ipv4(ip: str) -> bool:
    parts = ip.split(".")
    if len(parts) != 4:
        return False
    try:
        return all(0 <= int(p) <= 255 for p in parts)
    except ValueError:
        return False


def ping_avg_ms(ip: str, count: int = 3, timeout: int = 1) -> Optional[float]:
    cmd = ["ping", "-c", str(count), "-W", str(timeout), ip]
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=count * (timeout + 1))
        if res.returncode != 0:
            return None
        avg = None
        for line in res.stdout.splitlines():
            if "min/avg/max" in line or "rtt" in line:
                try:
                    nums = line.split("=")[1].strip().split(" ")[0].split("/")
                    avg = float(nums[1])
                except Exception:
                    pass
        return avg
    except Exception:
        return None


def pick_best_ips(ips: List[str], top_n: int = 5) -> List[Tuple[str, float]]:
    results: List[Tuple[str, float]] = []
    log(f"开始对 {len(ips)} 个IP进行延迟测试...")
    for ip in ips:
        avg = ping_avg_ms(ip)
        if avg is not None:
            results.append((ip, avg))
    results.sort(key=lambda x: x[1])
    log(f"延迟测试完成。共 {len(results)} 个IP可达。")
    return results[:top_n]


def cf_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "Authorization": f"Bearer {CF_API_TOKEN}",
        "Content-Type": "application/json",
    })
    return s


def cf_get_existing_records(s: requests.Session, zone_id: str, name: str) -> List[Dict]:
    url = f"https://api.cloudflare.com/client/v4/zones/{zone_id}/dns_records"
    params = {"type": "A", "name": name, "page": 1, "per_page": 100}
    r = s.get(url, params=params)
    if r.status_code != 200:
        raise RuntimeError(f"Cloudflare列表API错误: {r.status_code} {r.text}")
    data = r.json()
    if not data.get("success"):
        raise RuntimeError(f"Cloudflare列表失败: {data}")
    return data["result"]


def cf_delete_record(s: requests.Session, zone_id: str, record_id: str) -> bool:
    url = f"https://api.cloudflare.com/client/v4/zones/{zone_id}/dns_records/{record_id}"
    r = s.delete(url)
    if r.status_code != 200:
        return False
    return r.json().get("success", False)


def cf_create_a_record(s: requests.Session, zone_id: str, name: str, ip: str, proxied: bool, ttl: int) -> bool:
    url = f"https://api.cloudflare.com/client/v4/zones/{zone_id}/dns_records"
    payload = {"type": "A", "name": name, "content": ip, "proxied": proxied, "ttl": ttl}
    r = s.post(url, data=json.dumps(payload))
    if r.status_code not in (200, 201):
        log(f"创建IP {ip} 失败: {r.status_code} {r.text}")
        return False
    return r.json().get("success", False)


def send_telegram(message: str) -> None:
    if not TG_ENABLE:
        log("未设置Telegram环境变量，跳过TG通知。")
        return
        
    if TG_HOST and not TG_HOST.startswith(('http://', 'https://', 'socks5://')):
        api_host = TG_HOST
    else:
        api_host = "api.telegram.org"
        
    base_url = f"https://{api_host}/bot{TG_BOT_TOKEN}/sendMessage"
    # --------------------------
    
    params = {
        "chat_id": TG_CHAT_ID, 
        "text": message, 
        "parse_mode": "Markdown", 
        "disable_web_page_preview": True
    }
    
    proxies = None
    
    try:
        with requests.Session() as s:
            r = s.post(base_url, data=params, timeout=20, proxies=proxies)
            
            if r.status_code != 200:
                log(f"Telegram API 返回非200状态码: {r.status_code} {r.text}")
            else:
                log("Telegram 推送成功。")
                
    except ConnectionResetError as e:
        log(f"Telegram 推送失败（连接被重置）: {e}")
    except requests.exceptions.RequestException as e:
        log(f"Telegram 推送发生请求异常: {e}")


def main():
    require_env()

    log(f"开始对记录: {CF_RECORD_NAME} 执行自动更新任务")
    all_ips = read_ips(IP_FILE_PATH)
    log(f"从 {IP_FILE_PATH} 中加载了 {len(all_ips)} 个候选IP")

    best = pick_best_ips(all_ips, top_n=5)
    if not best:
        log("错误：Ping测试后没有可用的IP。任务中止。")
        send_telegram(f"❗ *{CF_RECORD_NAME}*: Ping测试后无可用IP。任务中止。")
        sys.exit(1)

    best_ips = [ip for ip, ms in best]
    log("根据平均延迟排序的前5个IP (ms): " + ", ".join([f"{ip}({ms:.1f})" for ip, ms in best]))

    log(f"Cloudflare 代理状态设置为: {'启用' if CF_SHOULD_PROXY else '禁用 (DNS Only)'}")
    
    s = cf_session()
    try:
        existing = cf_get_existing_records(s, CF_ZONE_ID, CF_RECORD_NAME)
    except Exception as e:
        log(f"错误：获取现有记录失败: {e}")
        send_telegram(f"❗ *{CF_RECORD_NAME}*：获取现有记录失败。\n```\n{e}\n```")
        sys.exit(1)

    current_a_records = [rec for rec in existing if rec.get("type") == "A" and rec.get("name") == CF_RECORD_NAME]
    existing_ips = sorted([rec.get("content") for rec in current_a_records])
    target_ips = sorted(best_ips)

    pushed = 0
    skipped = 0
    failed = 0
    deleted = 0

    if existing_ips == target_ips:
        skipped = len(target_ips)
        log(f"现有IP与选择的IP一致；跳过更新。 ({', '.join(target_ips)})")
        send_telegram(f"ℹ️ *{CF_RECORD_NAME}*: IP无变化。当前IP: `{', '.join(target_ips)}`")
        return

    log(f"当前IP: {existing_ips}, 目标IP: {target_ips} - 准备更新。")

    for rec in current_a_records:
        ok = cf_delete_record(s, CF_ZONE_ID, rec.get("id"))
        if ok:
            deleted += 1
        else:
            failed += 1
            log(f"警告：删除旧记录ID {rec.get('id')} 失败。")

    for ip in target_ips:
        ok = cf_create_a_record(s, CF_ZONE_ID, CF_RECORD_NAME, ip, CF_SHOULD_PROXY, CF_TTL)
        if ok:
            pushed += 1
        else:
            failed += 1

    summary = (
        f"Cloudflare更新总结 {CF_RECORD_NAME}: "
        f"新增={pushed}, 遗漏={skipped}, 删除={deleted}, 失败={failed}. "
        f"最终IP: {', '.join(target_ips)}"
    )
    log(summary)

    emoji = "✅" if failed == 0 else "⚠️"
    
    ip_list_str = "\n".join([f"- `{ip}`" for ip in target_ips])
    
    tg_msg = (
        f"{emoji} *{CF_RECORD_NAME}* Cloudflare DNS 更新完成\n\n"
        f"| 状态 | 数量 |\n"
        f"| :--- | :---: |\n"
        f"| 新增/推送 | {pushed} |\n"
        f"| 遗漏 (无变化) | {skipped} |\n"
        f"| 删除 (旧记录) | {deleted} |\n"
        f"| 失败 | {failed} |\n\n"
        f"*代理状态*: {'启用代理' if CF_SHOULD_PROXY else '禁用代理 (DNS Only)'}\n"
        f"*最终生效的IP列表 ({len(target_ips)} 个)*:\n{ip_list_str}"
    )
    send_telegram(tg_msg)


if __name__ == "__main__":
    main()
