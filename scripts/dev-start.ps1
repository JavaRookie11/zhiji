#!/usr/bin/env pwsh
# 本地开发环境启动脚本（Windows，免安装便携版工具链，位于 E:\tools）
# 用法：powershell -ExecutionPolicy Bypass -File E:\project\scripts\dev-start.ps1

$ErrorActionPreference = 'Stop'

$MySqlBase = 'E:\tools\mysql\mysql-8.0.28-winx64'
$RedisDir  = 'E:\tools\redis8\Redis-8.12.2-Windows-x64-msys2'  # Celery 5.7 需要 Redis >= 6.2
$ApiDir    = 'E:\project\api'
$Py        = 'E:\project\api\.venv\Scripts\python.exe'

if (-not (Get-Process mysqld -ErrorAction SilentlyContinue)) {
    Write-Host '启动 MySQL ...'
    Start-Process -FilePath "$MySqlBase\bin\mysqld.exe" -ArgumentList '--defaults-file=E:\tools\mysql\my.ini' -WindowStyle Hidden
    Start-Sleep -Seconds 8
} else { Write-Host 'MySQL 已在运行' }

if (-not (Get-Process redis-server -ErrorAction SilentlyContinue)) {
    Write-Host '启动 Redis ...'
    Start-Process -FilePath "$RedisDir\redis-server.exe" -ArgumentList '--port 6379' -WorkingDirectory $RedisDir -WindowStyle Hidden
    Start-Sleep -Seconds 2
} else { Write-Host 'Redis 已在运行' }

Write-Host '启动 API（http://127.0.0.1:8000，文档 /docs）...'
& $Py -m uvicorn app.main:app --app-dir $ApiDir --host 127.0.0.1 --port 8000
