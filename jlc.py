# -*- coding: UTF-8 -*-
"""嘉立创金豆自动签到（AccessToken 版）

登录由用户手动完成，本脚本只使用手动抓取到的 X-JLC-AccessToken 调用
m.jlc.com 接口完成每日签到、第七天奖励领取与金豆余额查询。

参考实现: https://github.com/Foticing/LC-AutoSign
"""

import os
import sys
import time
import random
import requests
from datetime import datetime
from collections import defaultdict

try:
    from serverchan_sdk import sc_send
except Exception:  # 未安装 serverchan_sdk 时允许脚本继续运行
    sc_send = None

# 全局变量用于收集总结日志
in_summary = False
summary_logs = []


def log(msg):
    full_msg = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    print(full_msg, flush=True)
    if in_summary:
        summary_logs.append(msg)  # 只收集纯消息，无时间戳


# ======== 接口配置 ========

url = 'https://m.jlc.com/api/activity/sign/signIn?source=3'
gold_bean_url = 'https://m.jlc.com/api/appPlatform/center/assets/selectPersonalAssetsInfo'
seventh_day_url = 'https://m.jlc.com/api/activity/sign/receiveVoucher'

USER_AGENT = (
    'Mozilla/5.0 (iPhone; CPU iPhone OS 17_2_1 like Mac OS X) '
    'AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Html5Plus/1.0 (Immersed/20) JlcMobileApp'
)


# ======== 工具函数 ========

def mask_account(account):
    """打印时隐藏部分账号信息"""
    if not account:
        return '****'
    account = str(account)
    if len(account) >= 4:
        return account[:2] + '****' + account[-2:]
    return '****'


def build_headers(access_token):
    return {
        'X-JLC-AccessToken': access_token,
        'User-Agent': USER_AGENT,
        'Accept': 'application/json, text/plain, */*',
        'Referer': 'https://m.jlc.com/',
    }


def is_token_error(status_code):
    return status_code in (401, 403)


# ======== 推送通知 ========

def send_msg_by_server(send_key, title, content):
    """Server 酱推送（与 LC-AutoSign 的 SEND_KEY_LIST 用法一致）"""
    push_url = f'https://sctapi.ftqq.com/{send_key}.send'
    data = {
        'title': title,
        'desp': content,
    }
    try:
        response = requests.post(push_url, data=data, timeout=15)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        log(f"❌ 推送请求异常: {str(e)}")
        return None
    except Exception as e:
        log(f"❌ 推送未知异常: {str(e)}")
        return None


# ======== 单个账号签到逻辑 ========

def sign_in(access_token, account_index=0, retries=3, backoff=10):
    """使用 AccessToken 为单个账号执行签到，返回结果字典。"""
    result = {
        'account_index': account_index,
        'success': False,
        'status': '未知',
        'customer_code': '',
        'initial_jindou': 0,
        'final_jindou': 0,
        'jindou_reward': 0,
        'message': '',
    }
    headers = build_headers(access_token)

    for attempt in range(1, retries + 1):
        try:
            # 1. 获取金豆信息（同时获取 customerCode 用于展示）
            bean_response = requests.get(gold_bean_url, headers=headers, timeout=15)
            if is_token_error(bean_response.status_code):
                result['status'] = 'Token无效'
                result['message'] = (
                    f"❌ 账号{account_index} AccessToken 无效或已过期"
                    f"（HTTP {bean_response.status_code}），请重新手动登录获取"
                )
                log(result['message'])
                return result
            bean_response.raise_for_status()
            bean_result = bean_response.json()

            if not bean_result.get('success'):
                message = bean_result.get('message', '未知错误')
                result['status'] = '获取金豆信息失败'
                result['message'] = f"❌ 账号{account_index} 获取金豆信息失败 - {message}"
                log(result['message'])
                return result

            bean_data = bean_result.get('data') or {}
            customer_code = bean_data.get('customerCode', '')
            integral_voucher = bean_data.get('integralVoucher', 0) or 0
            display_account = mask_account(customer_code)
            result['customer_code'] = display_account
            result['initial_jindou'] = integral_voucher

            # 2. 执行签到请求
            sign_response = requests.get(url, headers=headers, timeout=15)
            if is_token_error(sign_response.status_code):
                result['status'] = 'Token无效'
                result['message'] = (
                    f"❌ 账号({display_account}) AccessToken 无效或已过期"
                    f"（HTTP {sign_response.status_code}），请重新手动登录获取"
                )
                log(result['message'])
                return result
            sign_response.raise_for_status()
            sign_result = sign_response.json()

            # 3. 检查签到结果
            if not sign_result.get('success'):
                message = sign_result.get('message', '未知错误')
                if '已签到' in message or '已经签到' in message:
                    result['success'] = True
                    result['status'] = '今日已签到'
                    result['final_jindou'] = integral_voucher
                    result['message'] = (
                        f"ℹ️ 账号({display_account}) 今日已签到，当前金豆：{integral_voucher}"
                    )
                    log(result['message'])
                    return result

                result['status'] = '签到失败'
                result['message'] = f"❌ 账号({display_account}) 签到失败 - {message}"
                log(result['message'])
                return result

            # 4. 解析签到数据
            sign_data = sign_result.get('data') or {}
            gain_num = sign_data.get('gainNum')
            status = sign_data.get('status')

            if status and status > 0:
                if gain_num is not None and gain_num != 0:
                    final_jindou = integral_voucher + gain_num
                    result['success'] = True
                    result['status'] = '签到成功'
                    result['final_jindou'] = final_jindou
                    result['jindou_reward'] = gain_num
                    result['message'] = (
                        f"✅ 账号({display_account})：获取{gain_num}个金豆，"
                        f"当前总数：{final_jindou}"
                    )
                    log(result['message'])
                    return result

                # 当天签到无直接金豆，按第七天奖励处理
                seventh_response = requests.get(seventh_day_url, headers=headers, timeout=15)
                seventh_response.raise_for_status()
                seventh_result = seventh_response.json()

                if seventh_result.get('success'):
                    final_jindou = integral_voucher + 8
                    result['success'] = True
                    result['status'] = '第七天签到成功'
                    result['final_jindou'] = final_jindou
                    result['jindou_reward'] = 8
                    result['message'] = (
                        f"🎉 账号({display_account})：第七天签到成功，"
                        f"当前金豆总数：{final_jindou}"
                    )
                    log(result['message'])
                else:
                    error_msg = seventh_result.get('message', '未知错误')
                    result['status'] = '第七天领奖失败'
                    result['final_jindou'] = integral_voucher
                    result['message'] = (
                        f"ℹ️ 账号({display_account}) 第七天签到失败，无金豆获取 - {error_msg}"
                    )
                    log(result['message'])
                return result

            # status <= 0：今日已签到或未满足签到条件
            result['success'] = True
            result['status'] = '今日已签到'
            result['final_jindou'] = integral_voucher
            result['message'] = (
                f"ℹ️ 账号({display_account}) 今日已签到或无需签到，当前金豆：{integral_voucher}"
            )
            log(result['message'])
            return result

        except requests.exceptions.RequestException as e:
            log(f"⚠️ [账号{account_index}] 第{attempt}次请求失败: {str(e)}")
            if attempt < retries:
                wait = backoff * attempt
                log(f"⏳ {wait} 秒后重试...")
                time.sleep(wait)
            else:
                result['status'] = '请求失败'
                result['message'] = f"❌ 账号{account_index} 已重试 {retries} 次仍失败"
                log(result['message'])
                return result
        except ValueError as e:
            result['status'] = '响应解析失败'
            result['message'] = f"❌ 账号{account_index} 响应解析失败: {str(e)}"
            log(result['message'])
            return result
        except Exception as e:
            result['status'] = '未知错误'
            result['message'] = f"❌ 账号{account_index} 未知错误: {str(e)}"
            log(result['message'])
            return result

    return result


# ======== 日志推送（保留原仓库的多渠道推送能力）=======

def push_summary():
    if not summary_logs:
        return

    title = "嘉立创签到总结"
    text = "\n".join(summary_logs)

    # Telegram
    telegram_bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
    telegram_chat_id = os.getenv('TELEGRAM_CHAT_ID')
    if telegram_bot_token and telegram_chat_id:
        try:
            api_url = f"https://api.telegram.org/bot{telegram_bot_token}/sendMessage"
            params = {'chat_id': telegram_chat_id, 'text': text}
            response = requests.get(api_url, params=params, timeout=15)
            if response.status_code == 200:
                log("Telegram-日志已推送")
        except Exception:
            pass  # 静默失败

    # 企业微信 (WeChat Work)
    wechat_webhook_key = os.getenv('WECHAT_WEBHOOK_KEY')
    if wechat_webhook_key:
        try:
            if wechat_webhook_key.startswith('https://'):
                webhook_url = wechat_webhook_key
            else:
                webhook_url = f"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={wechat_webhook_key}"
            body = {"msgtype": "text", "text": {"content": text}}
            response = requests.post(webhook_url, json=body, timeout=15)
            if response.status_code == 200:
                log("企业微信-日志已推送")
        except Exception:
            pass

    # 钉钉 (DingTalk)
    dingtalk_webhook = os.getenv('DINGTALK_WEBHOOK')
    if dingtalk_webhook:
        try:
            if dingtalk_webhook.startswith('https://'):
                webhook_url = dingtalk_webhook
            else:
                webhook_url = f"https://oapi.dingtalk.com/robot/send?access_token={dingtalk_webhook}"
            body = {"msgtype": "text", "text": {"content": text}}
            response = requests.post(webhook_url, json=body, timeout=15)
            if response.status_code == 200:
                log("钉钉-日志已推送")
        except Exception:
            pass

    # PushPlus
    pushplus_token = os.getenv('PUSHPLUS_TOKEN')
    if pushplus_token:
        try:
            pushplus_url = "http://www.pushplus.plus/send"
            body = {"token": pushplus_token, "title": title, "content": text}
            response = requests.post(pushplus_url, json=body, timeout=15)
            if response.status_code == 200:
                log("PushPlus-日志已推送")
        except Exception:
            pass

    # Server酱
    serverchan_sckey = os.getenv('SERVERCHAN_SCKEY')
    if serverchan_sckey:
        try:
            sc_url = f"https://sctapi.ftqq.com/{serverchan_sckey}.send"
            body = {"title": title, "desp": text}
            response = requests.post(sc_url, data=body, timeout=15)
            if response.status_code == 200:
                log("Server酱-日志已推送")
        except Exception:
            pass

    # Server酱3
    serverchan3_sckey = os.getenv('SERVERCHAN3_SCKEY')
    if serverchan3_sckey and sc_send is not None:
        try:
            options = {"tags": "嘉立创|签到"}
            response = sc_send(serverchan3_sckey, title, text, options)
            if response.get("code") == 0:
                log("Server酱3-日志已推送")
            else:
                log(f"Server酱推送失败: {response.get('message')}")
        except Exception as e:
            log(f"Server酱推送异常: {str(e)}")

    # 酷推 (CoolPush)
    coolpush_skey = os.getenv('COOLPUSH_SKEY')
    if coolpush_skey:
        try:
            coolpush_url = f"https://push.xuthus.cc/send/{coolpush_skey}?c={text}"
            response = requests.get(coolpush_url, timeout=15)
            if response.status_code == 200:
                log("酷推-日志已推送")
        except Exception:
            pass

    # 自定义API
    custom_webhook = os.getenv('CUSTOM_WEBHOOK')
    if custom_webhook:
        try:
            body = {"title": title, "content": text}
            response = requests.post(custom_webhook, json=body, timeout=15)
            if response.status_code == 200:
                log("自定义API-日志已推送")
        except Exception:
            pass


def send_group_notifications(all_results):
    """按 SEND_KEY_LIST 分组推送（与 LC-AutoSign 的配置方式保持一致）"""
    send_keys = [k.strip() for k in os.getenv('SEND_KEY_LIST', '').split(',') if k.strip()]
    if not send_keys:
        return

    pairs = min(len(send_keys), len(all_results))
    if len(send_keys) != len(all_results):
        log(f"⚠️ SEND_KEY_LIST 数量({len(send_keys)})与 TOKEN_LIST 数量({len(all_results)})不一致，仅按前 {pairs} 个推送")

    groups = defaultdict(list)
    for i in range(pairs):
        groups[send_keys[i]].append(all_results[i]['message'] or f"账号{i + 1}: {all_results[i]['status']}")

    for send_key, messages in groups.items():
        response = send_msg_by_server(send_key, "嘉立创签到汇总", "\n\n".join(messages))
        if response and response.get('code') == 0:
            log(f"✅ Server酱通知发送成功 (SendKey: {send_key[:5]}...)")
        else:
            error_msg = response.get('message') if response else '网络异常或推送服务无响应'
            log(f"❌ Server酱通知发送失败 (SendKey: {send_key[:5]}...): {error_msg}")


# ======== 主函数 ========

def main():
    global in_summary

    # Token 来源：优先命令行第 1 个参数，其次环境变量 TOKEN_LIST
    if len(sys.argv) >= 2 and sys.argv[1].strip():
        raw_tokens = sys.argv[1]
    else:
        raw_tokens = os.getenv('TOKEN_LIST', '')
    tokens = [t.strip() for t in raw_tokens.split(',') if t.strip()]

    # 失败退出标志：命令行第 2 个参数，或环境变量 ENABLE_FAILURE_EXIT
    if len(sys.argv) >= 3:
        enable_failure_exit = sys.argv[2].lower() == 'true'
    else:
        enable_failure_exit = os.getenv('ENABLE_FAILURE_EXIT', '').lower() == 'true'

    log(f"失败退出功能: {'开启' if enable_failure_exit else '关闭'}")

    if not tokens:
        log("❌ 未找到 AccessToken！")
        log("用法: TOKEN_LIST=token1,token2 python jlc.py")
        log("或  : python jlc.py token1,token2 [true]")
        sys.exit(1)

    total_accounts = len(tokens)
    log(f"开始处理 {total_accounts} 个账号的签到任务")

    all_results = []
    for i, token in enumerate(tokens, 1):
        log(f"开始处理第 {i}/{total_accounts} 个账号")
        result = sign_in(token, i)
        all_results.append(result)

        if i < total_accounts:
            wait_time = random.randint(3, 5)
            log(f"等待 {wait_time} 秒后处理下一个账号...")
            time.sleep(wait_time)

    # 按 SEND_KEY_LIST 分组推送（可选）
    send_group_notifications(all_results)

    # 输出详细总结
    log("=" * 60)
    in_summary = True
    log("📋 详细签到任务完成总结")
    log("=" * 60)

    success_count = 0
    total_jindou_reward = 0
    failed_accounts = []

    for result in all_results:
        account_index = result['account_index']
        retry_label = ""

        log(f"账号 {account_index} ({result['customer_code'] or '未知'}) 详细结果:{retry_label}")
        log(f"  ├── 签到状态: {result['status']}")

        if result['success']:
            success_count += 1
            if result['jindou_reward'] > 0:
                log(
                    f"  ├── 金豆变化: {result['initial_jindou']} → "
                    f"{result['final_jindou']} (+{result['jindou_reward']})"
                )
                total_jindou_reward += result['jindou_reward']
            else:
                log(f"  ├── 当前金豆: {result['final_jindou']}")
        else:
            failed_accounts.append(account_index)
            log(f"  └── 失败原因: {result['message']}")

        log("  " + "-" * 50)

    success_rate = (success_count / total_accounts) * 100 if total_accounts > 0 else 0
    log("📊 总体统计:")
    log(f"  ├── 总账号数: {total_accounts}")
    log(f"  ├── 签到成功/已签到: {success_count}/{total_accounts}")
    log(f"  ├── 成功率: {success_rate:.1f}%")
    if total_jindou_reward > 0:
        log(f"  ├── 总计获得金豆: +{total_jindou_reward}")

    if failed_accounts:
        log(f"  └── 失败账号: {', '.join(map(str, failed_accounts))}")
    else:
        log("  └── ✅ 所有账号全部签到成功!")

    log("=" * 60)

    # 推送总结
    push_summary()

    # 根据失败退出标志决定退出码
    if enable_failure_exit and failed_accounts:
        log(f"❌ 检测到失败的账号: {', '.join(map(str, failed_accounts))}")
        log("❌ 由于失败退出功能已开启，返回报错退出码以获得邮件提醒")
        sys.exit(1)
    else:
        if enable_failure_exit:
            log("✅ 所有账号签到成功，程序正常退出")
        else:
            log("✅ 程序正常退出")
        sys.exit(0)


if __name__ == '__main__':
    log("🏁 嘉立创自动签到任务开始")
    main()
    log("🏁 任务执行完毕")
