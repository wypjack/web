$ErrorActionPreference = "Stop"

Write-Host "启动后端服务 (uvicorn) ..."
$server = Start-Process -FilePath "python" -ArgumentList "-m uvicorn app:app --host 127.0.0.1 --port 8000" -PassThru
Start-Sleep -Seconds 2

Write-Host "创建公网隧道 (localhost.run) ..."
Write-Host "把下面输出中的 https://xxxx.lhr.life 链接发给别人即可访问。"
Write-Host "按 Ctrl+C 可关闭隧道；如需停止后端，请执行: Stop-Process -Id $($server.Id)"

ssh -o StrictHostKeyChecking=no -o ServerAliveInterval=60 -R 80:localhost:8000 nokey@localhost.run
