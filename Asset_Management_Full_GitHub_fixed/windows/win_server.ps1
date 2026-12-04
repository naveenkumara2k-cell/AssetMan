param(
    [int]$Port = 8765
)

$ErrorActionPreference = "Stop"
$BaseDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$DataFile = Join-Path $BaseDir "it_hardware_data.json"

function Get-LanIP {
    try {
        $ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object {
            $_.IPAddress -notlike "127.*" -and
            $_.IPAddress -notlike "169.254.*" -and
            $_.PrefixOrigin -ne "WellKnown"
        } | Select-Object -First 1 -ExpandProperty IPAddress)
        if ($ip) { return $ip }
    } catch {}
    return "127.0.0.1"
}

function Get-MimeType([string]$Ext) {
    switch ($Ext.ToLower()) {
        ".html" { return "text/html; charset=utf-8" }
        ".js"   { return "application/javascript; charset=utf-8" }
        ".json" { return "application/json; charset=utf-8" }
        ".css"  { return "text/css; charset=utf-8" }
        ".png"  { return "image/png" }
        ".ico"  { return "image/x-icon" }
        ".svg"  { return "image/svg+xml" }
        default { return "application/octet-stream" }
    }
}

$LanIP = Get-LanIP
$LocalUrl = "http://localhost:$Port"
$MobileUrl = "http://${LanIP}:$Port"

$Listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Any, $Port)
$Listener.Start()

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Asset Management - Windows 10/11 Server & Mobile Sync" -ForegroundColor White
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Windows App URL : $LocalUrl" -ForegroundColor Green
Write-Host "  Mobile Wi-Fi URL: $MobileUrl" -ForegroundColor Yellow
Write-Host "  Data File       : $DataFile" -ForegroundColor Gray
Write-Host "------------------------------------------------------------" -ForegroundColor DarkGray
Write-Host "  Keep this window open while using Mobile Wi-Fi Sync."
Write-Host "  If Windows Firewall asks, click 'Allow access'."
Write-Host "  Press Ctrl+C to stop the server."
Write-Host "============================================================" -ForegroundColor Cyan

# Launch Edge App Window
$Edge1 = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
$Edge2 = "${env:ProgramFiles}\Microsoft\Edge\Application\msedge.exe"
if (Test-Path $Edge1) {
    Start-Process $Edge1 -ArgumentList "--app=$LocalUrl", "--window-size=1280,820"
} elseif (Test-Path $Edge2) {
    Start-Process $Edge2 -ArgumentList "--app=$LocalUrl", "--window-size=1280,820"
} else {
    Start-Process $LocalUrl
}

function Send-HttpResponse($Stream, [int]$StatusCode, [string]$StatusText, [string]$ContentType, [byte[]]$BodyBytes) {
    $Header = "HTTP/1.1 $StatusCode $StatusText`r`nContent-Type: $ContentType`r`nContent-Length: $($BodyBytes.Length)`r`nCache-Control: no-store`r`nConnection: close`r`n`r`n"
    $HeaderBytes = [System.Text.Encoding]::ASCII.GetBytes($Header)
    $Stream.Write($HeaderBytes, 0, $HeaderBytes.Length)
    if ($BodyBytes.Length -gt 0) {
        $Stream.Write($BodyBytes, 0, $BodyBytes.Length)
    }
    $Stream.Flush()
}

try {
    while ($true) {
        $Client = $Listener.AcceptTcpClient()
        try {
            $Client.ReceiveTimeout = 5000
            $Stream = $Client.GetStream()
            $Buffer = New-Object byte[] 65536
            $Mem = New-Object System.IO.MemoryStream
            $HeaderEnd = -1
            $ContentLength = 0

            while ($true) {
                $Read = $Stream.Read($Buffer, 0, $Buffer.Length)
                if ($Read -le 0) { break }
                $Mem.Write($Buffer, 0, $Read)
                $AllBytes = $Mem.ToArray()
                $Text = [System.Text.Encoding]::UTF8.GetString($AllBytes)
                $HeaderEnd = $Text.IndexOf("`r`n`r`n")
                if ($HeaderEnd -ge 0) {
                    $HeadersPart = $Text.Substring(0, $HeaderEnd)
                    if ($HeadersPart -match "(?i)Content-Length:\s*(\d+)") {
                        $ContentLength = [int]$Matches[1]
                    }
                    $HeaderByteLen = [System.Text.Encoding]::UTF8.GetByteCount($HeadersPart + "`r`n`r`n")
                    if ($AllBytes.Length -ge ($HeaderByteLen + $ContentLength)) { break }
                }
            }

            $AllBytes = $Mem.ToArray()
            if ($AllBytes.Length -eq 0) { $Client.Close(); continue }
            $FullText = [System.Text.Encoding]::UTF8.GetString($AllBytes)
            $FirstLineEnd = $FullText.IndexOf("`r`n")
            if ($FirstLineEnd -lt 0) { $Client.Close(); continue }
            $RequestLine = $FullText.Substring(0, $FirstLineEnd).Split(" ")
            $Method = $RequestLine[0].ToUpper()
            $RawPath = ($RequestLine[1] -split "\?")[0]

            if ($Method -eq "GET" -and $RawPath -eq "/api/state") {
                $Json = if (Test-Path $DataFile) { [System.IO.File]::ReadAllText($DataFile, [System.Text.Encoding]::UTF8) } else { "{}" }
                Send-HttpResponse $Stream 200 "OK" "application/json; charset=utf-8" ([System.Text.Encoding]::UTF8.GetBytes($Json))
            }
            elseif ($Method -eq "POST" -and $RawPath -eq "/api/state") {
                $HeadersPart = $FullText.Substring(0, $HeaderEnd)
                $HeaderByteLen = [System.Text.Encoding]::UTF8.GetByteCount($HeadersPart + "`r`n`r`n")
                $BodyBytes = $AllBytes[$HeaderByteLen..($AllBytes.Length - 1)]
                $BodyText = [System.Text.Encoding]::UTF8.GetString($BodyBytes)
                [System.IO.File]::WriteAllText($DataFile, $BodyText, [System.Text.Encoding]::UTF8)
                $OkBytes = [System.Text.Encoding]::UTF8.GetBytes('{"ok":true}')
                Send-HttpResponse $Stream 200 "OK" "application/json; charset=utf-8" $OkBytes
            }
            elseif ($Method -eq "GET" -and $RawPath -eq "/api/network-info") {
                $InfoJson = "{`"localUrl`":`"$LocalUrl`",`"mobileUrl`":`"$MobileUrl`",`"dbPath`":`"JSON`"}"
                Send-HttpResponse $Stream 200 "OK" "application/json; charset=utf-8" ([System.Text.Encoding]::UTF8.GetBytes($InfoJson))
            }
            elseif ($Method -eq "GET" -and $RawPath -eq "/api/warranty-lookup") {
                $WJson = '{"found":false,"reason":"Use OEM lookup button"}'
                Send-HttpResponse $Stream 200 "OK" "application/json; charset=utf-8" ([System.Text.Encoding]::UTF8.GetBytes($WJson))
            }
            elseif ($Method -eq "GET") {
                $RelPath = if ($RawPath -eq "/") { "index.html" } else { $RawPath.TrimStart("/") }
                $Allowed = @("index.html","manifest.json","sw.js","app_icon_192.png","app_icon_512.png","app_icon.ico")
                $SafePath = if ($Allowed -contains $RelPath) { Join-Path $BaseDir $RelPath } else { "" }
                if ($SafePath -and (Test-Path $SafePath -PathType Leaf)) {
                    $FileBytes = [System.IO.File]::ReadAllBytes($SafePath)
                    $Mime = Get-MimeType ([System.IO.Path]::GetExtension($SafePath))
                    Send-HttpResponse $Stream 200 "OK" $Mime $FileBytes
                } else {
                    Send-HttpResponse $Stream 404 "Not Found" "text/plain" ([System.Text.Encoding]::ASCII.GetBytes("Not Found"))
                }
            }
            else {
                Send-HttpResponse $Stream 404 "Not Found" "text/plain" ([System.Text.Encoding]::ASCII.GetBytes("Not Found"))
            }
        } catch {
            # Ignore client disconnect
        } finally {
            $Client.Close()
        }
    }
} finally {
    $Listener.Stop()
}
