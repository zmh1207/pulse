# 部署说明（公共服务器 / 普通账号）

适用于只有普通账号、根目录是 `/home/xxx` 的共享服务器。全部装在家目录，不需要 root。

## 一条命令

```bash
cd ~/pulse
PORT=8000 bash deploy/install-nonroot.sh
```

脚本做四件事：建 venv 装依赖 → 生成 `run.sh` / `stop.sh` → 后台启动并通过健康检查 → 写入 `crontab @reboot`（服务器重启后自动拉起）。

端口取 `PORT`，被占用会自动顺延；装完会打印实际使用的端口。

## 日常命令

```bash
~/pulse/run.sh              # 启动（重复执行不会起第二个）
~/pulse/stop.sh             # 停止
tail -f ~/pulse/logs/app.log # 看日志
```

## 端口不通怎么办

共享服务器常由管理员在防火墙/NAT 上只放行少数端口。两条出路：

1. 问管理员哪个端口可以对外访问，然后 `PORT=那个端口 bash deploy/install-nonroot.sh`
2. 完全不占端口，走内网穿透（见下）

## 不占端口：临时公网地址

```bash
cd ~/pulse && mkdir -p bin && cd bin
curl -L -o cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64
chmod +x cloudflared
nohup ./cloudflared tunnel --url http://127.0.0.1:8000 > ../logs/tunnel.log 2>&1 &
grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' ../logs/tunnel.log | head -1
```

拿到的 `https://xxx.trycloudflare.com` 全世界都能打开，自带 HTTPS。缺点：每次重启地址会变，长期使用需要 Cloudflare 账号建固定隧道。

## 用 root 的服务器

改用 `sudo bash deploy/server-install.sh`，会装成 systemd 服务并监听 80 端口。