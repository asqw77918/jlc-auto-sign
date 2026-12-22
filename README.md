# 嘉立创自动签到工具（AccessToken 版）
*基于原项目 [zhangMonday/jlc-auto-sign](https://github.com/zhangMonday/jlc-auto-sign) 修改*

[立创开源平台](https://oshwhub.com/)

[嘉立创金豆中心](https://activity.jlc.com/goods/goodsList?spm=JLC.MEMBER)

---

## 项目简介

由于立创登录页启用了新版滑块风控，自动登录已不可用。本项目改为手动登录获取 **AccessToken**，脚本仅使用 Token 调用金豆接口完成后续签到任务。

实现逻辑参考：[Foticing/LC-AutoSign](https://github.com/Foticing/LC-AutoSign)

- 支持多账号签到（多个 Token 用英文逗号 `,` 分隔）
- 支持自动签到获取金豆
- 自动判断第七天签到并领取奖励（8 金豆）
- 查询并展示当前金豆余额
- 支持 Server 酱分组推送（`SEND_KEY_LIST`）
- 保留原仓库多渠道日志推送（Telegram / 企业微信 / 钉钉 / PushPlus / Server酱 / 酷推 / 自定义 API）
- 支持失败退出码（用于触发 GitHub Actions 失败邮件提醒）

> 说明：本脚本不再进行登录和开源平台（oshwhub）页面签到，只负责 m.jlc.com 金豆签到；登录由用户手动完成。

---

## 🔧 获取 AccessToken（手动登录）

1. 使用手机或浏览器打开 [https://m.jlc.com](https://m.jlc.com) 并手动登录你的账号
2. 打开开发者工具（电脑浏览器按 `F12` → 切换 `Ctrl+Shift+M` 手机模式）
3. 在 **Network** 中任意选择一个 `m.jlc.com` 的 API 请求
4. 在请求头（Request Headers）中找到 `X-JLC-AccessToken`，复制其值
5. 多个账号用英文逗号 `,` 分隔，例如：`token1,token2`
6. 获取后**不要手动退出账号**，否则可能导致 Token 失效；Token 过期后重新手动登录抓取即可

---

## ⚙️ 配置说明

### GitHub Actions 配置

1. Fork 本仓库
2. 进入仓库 **Settings → Secrets and variables → Actions → New repository secret**
3. 添加以下 Secrets：

| 变量名 | 是否必需 | 示例值 | 说明 |
| --- | --- | --- | --- |
| `TOKEN_LIST` | 必需 | `token1,token2` | 多个 Token 用英文逗号分隔，不要加引号 |
| `SEND_KEY_LIST` | 可选 | `key1,key2` | Server 酱 SendKey，与 Token 一一对应；数量可以相同或不同 |
| `ENABLE_FAILURE_EXIT` | 可选 | `true` | 任意账号失败时返回非零退出码，触发 Actions 失败邮件 |

> 其他推送渠道（Telegram、企业微信 Webhook、钉钉 Webhook、PushPlus、SERVERCHAN_SCKEY、SERVERCHAN3_SCKEY、COOLPUSH_SKEY、CUSTOM_WEBHOOK）可通过环境变量配置，见 `push_summary()`。

### 定时执行

在 `.github/workflows/main.yml` 中修改 cron 时间即可，默认北京时间 7 点（23:00 UTC）和 19 点（11:00 UTC）。

---

## 💻 本地运行

环境要求：Python 3.7+

```bash
pip install -r requirements.txt
```

方式一（环境变量）：

```bash
# Linux / macOS
TOKEN_LIST="token1,token2" SEND_KEY_LIST="key1,key2" python jlc.py

# Windows PowerShell
$env:TOKEN_LIST="token1,token2"; python jlc.py
```

方式二（命令行参数）：

```bash
python jlc.py "token1,token2" true
```

- 第 1 个参数为 Token 列表（也可通过环境变量 `TOKEN_LIST` 提供）
- 第 2 个参数为失败退出标志，可选：`true` 开启 / 不传或任意其他值关闭

---

## 📋 执行流程

1. 调用 `selectPersonalAssetsInfo` 获取 `customerCode` 与当前金豆数量（`integralVoucher`）
2. 调用 `signIn?source=3` 执行签到
3. 若签到成功返回 `gainNum`，记录本次获得金豆；若 `gainNum` 为空/0，则调用 `receiveVoucher` 领取第七天奖励
4. 汇总签到结果并推送通知

---

## 📄 License

本项目遵循 MIT License，欢迎自由使用和修改。

## 致谢

- [zhangMonday/jlc-auto-sign](https://github.com/zhangMonday/jlc-auto-sign)
- [Foticing/LC-AutoSign](https://github.com/Foticing/LC-AutoSign)
- [wmathor/Check_In](https://github.com/wmathor/Check_In)
- [sudojia/AutoTaskScript](https://github.com/sudojia/AutoTaskScript/)
