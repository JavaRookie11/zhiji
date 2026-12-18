#!/usr/bin/env pwsh
# 重建开发库：执行 db/schema.sql + db/seed.sql（会清空已有 aidrama 库）
# 用法：powershell -ExecutionPolicy Bypass -File E:\project\scripts\init-db.ps1

$ErrorActionPreference = 'Stop'
$MySql = 'E:\tools\mysql\mysql-8.0.28-winx64\bin\mysql.exe'
$Root  = 'E:\project'

Write-Host '删除旧库 aidrama（如果存在）...'
& $MySql -u root -h 127.0.0.1 -P 3306 -e 'DROP DATABASE IF EXISTS aidrama;'

Write-Host '执行 schema.sql ...'
& $MySql -u root -h 127.0.0.1 -P 3306 --default-character-set=utf8mb4 -e "source E:/project/db/schema.sql"
if ($LASTEXITCODE -ne 0) { throw 'schema.sql 执行失败' }

Write-Host '执行 seed.sql ...'
& $MySql -u root -h 127.0.0.1 -P 3306 --default-character-set=utf8mb4 -e "source E:/project/db/seed.sql"
if ($LASTEXITCODE -ne 0) { throw 'seed.sql 执行失败' }

Write-Host '完成。表数量：'
& $MySql -u root -h 127.0.0.1 -P 3306 -e "SELECT COUNT(*) AS tables_count FROM information_schema.tables WHERE table_schema='aidrama';"
