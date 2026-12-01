# ==============================================================================
# sys_downloader.ps1 - 支援 HTTP Range 斷線續傳與進度顯示的共用下載引擎
# ==============================================================================

Add-Type -AssemblyName System.Net.Http

function Invoke-ResumableDownload {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Url,

        [Parameter(Mandatory = $true)]
        [string]$DestinationPath,

        [string]$DisplayName = ""
    )

    if ([string]::IsNullOrWhiteSpace($DisplayName)) {
        $DisplayName = [System.IO.Path]::GetFileName($DestinationPath)
    }

    $destDir = [System.IO.Path]::GetDirectoryName($DestinationPath)
    if (-not [string]::IsNullOrWhiteSpace($destDir) -and -not (Test-Path $destDir)) {
        New-Item -ItemType Directory -Path $destDir -Force | Out-Null
    }

    $tempPartPath = "$DestinationPath.part"
    $existingBytes = 0L

    if (Test-Path $tempPartPath) {
        $existingBytes = (Get-Item $tempPartPath).Length
    }

    $httpClient = $null
    $response   = $null
    $netStream  = $null
    $fileStream = $null

    try {
        # 設定自動跟隨重導向（GitHub Release 與 HuggingFace 皆會重導向至 CDN）
        $handler = New-Object System.Net.Http.HttpClientHandler
        $handler.AllowAutoRedirect = $true
        $handler.MaxAutomaticRedirections = 10

        $httpClient = New-Object System.Net.Http.HttpClient($handler)
        $httpClient.Timeout = [System.TimeSpan]::FromHours(6) # 避免大型 GGUF 模型下載超時
        $httpClient.DefaultRequestHeaders.Add("User-Agent", "AI-Game-Downloader/1.0")

        $request = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::Get, $Url)

        # 若存在暫存檔，帶入 Range 標頭請求斷線續傳
        if ($existingBytes -gt 0) {
            $request.Headers.Range = New-Object System.Net.Http.Headers.RangeHeaderValue($existingBytes, $null)
            Write-UiMessage -Message "偵測到未完成檔案，嘗試從 $([Math]::Round($existingBytes / 1MB, 2)) MB 處斷線續傳：$DisplayName" -Type Info
        } else {
            Write-UiMessage -Message "開始下載：$DisplayName" -Type Info
        }

        # 僅先讀取標頭，不將整個檔案緩衝進記憶體
        $response = $httpClient.SendAsync($request, [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()

        # 處理 416 (Requested Range Not Satisfiable)：通常代表檔案其實已經完整下載在 .part 中
        if ($response.StatusCode -eq [System.Net.HttpStatusCode]::RequestedRangeNotSatisfiable) {
            if (Test-Path $DestinationPath) { Remove-Item $DestinationPath -Force }
            Move-Item -Path $tempPartPath -Destination $DestinationPath -Force
            Write-UiMessage -Message "檔案已完整存在，驗證完成：$DisplayName" -Type Success
            return $true
        }

        # 檢查 HTTP 錯誤狀態碼 (例如 404, 403, 500)
        if (-not $response.IsSuccessStatusCode) {
            $statusCode = [int]$response.StatusCode
            $reason     = $response.ReasonPhrase
            throw "伺服器回應錯誤 (HTTP $statusCode $reason)，URL: $Url"
        }

        # 判斷伺服器是否接受續傳 (206 Partial Content) 或要求重新下載 (200 OK)
        $isResuming = ($response.StatusCode -eq [System.Net.HttpStatusCode]::PartialContent)
        if ($existingBytes -gt 0 -and -not $isResuming) {
            Write-UiMessage -Message "目標伺服器不支援斷線續傳，將從頭開始下載..." -Type Warning
            $existingBytes = 0L
        }

        $contentLength = $response.Content.Headers.ContentLength
        $totalBytes    = if ($null -ne $contentLength) { $existingBytes + $contentLength } else { -1L }

        $fileMode   = if ($isResuming -and $existingBytes -gt 0) { [System.IO.FileMode]::Append } else { [System.IO.FileMode]::Create }
        $fileStream = New-Object System.IO.FileStream($tempPartPath, $fileMode, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None, 65536)
        $netStream  = $response.Content.ReadAsStreamAsync().GetAwaiter().GetResult()

        $buffer          = New-Object byte[] 65536 # 64KB 緩衝區
        $downloadedBytes = $existingBytes
        $stopwatch       = [System.Diagnostics.Stopwatch]::StartNew()
        $lastUpdateMs    = 0L
        $lastBytes       = $downloadedBytes

        while (($bytesRead = $netStream.Read($buffer, 0, $buffer.Length)) -gt 0) {
            $fileStream.Write($buffer, 0, $bytesRead)
            $downloadedBytes += $bytesRead

            $elapsedMs = $stopwatch.ElapsedMilliseconds
            if (($elapsedMs - $lastUpdateMs) -ge 250) {
                $deltaSec  = ($elapsedMs - $lastUpdateMs) / 1000.0
                $speedMBs  = if ($deltaSec -gt 0) { (($downloadedBytes - $lastBytes) / 1MB) / $deltaSec } else { 0 }
                $dlMB      = [Math]::Round($downloadedBytes / 1MB, 2)

                if ($totalBytes -gt 0) {
                    $totMB   = [Math]::Round($totalBytes / 1MB, 2)
                    $percent = [Math]::Round(($downloadedBytes / $totalBytes) * 100, 1)
                    $barLen  = 25
                    $filled  = [Math]::Floor(($percent / 100) * $barLen)
                    $bar     = ("#" * $filled) + ("-" * ($barLen - $filled))
                    Write-Host ("`r  [{0}] {1,5:N1}% | {2} / {3} MB | {4,5:N2} MB/s   " -f $bar, $percent, $dlMB, $totMB, $speedMBs) -NoNewline -ForegroundColor Cyan
                } else {
                    Write-Host ("`r  已下載: {0} MB | 速度: {1,5:N2} MB/s   " -f $dlMB, $speedMBs) -NoNewline -ForegroundColor Cyan
                }

                $lastUpdateMs = $elapsedMs
                $lastBytes    = $downloadedBytes
            }
        }

        $fileStream.Flush()
        $fileStream.Close()
        $fileStream = $null
        $netStream.Close()
        $netStream = $null

        Write-Host "" # 結束單行進度條

        # 驗證完整大小（若伺服器有提供 Content-Length）
        if ($totalBytes -gt 0 -and $downloadedBytes -lt $totalBytes) {
            throw "連線意外中斷，檔案尚未下載完整 ($downloadedBytes / $totalBytes bytes)。下次執行將自動續傳。"
        }

        # 下載完成，將 .part 正式更名為目標檔案
        if (Test-Path $DestinationPath) { Remove-Item $DestinationPath -Force }
        Move-Item -Path $tempPartPath -Destination $DestinationPath -Force

        Write-UiMessage -Message "下載完成：$DisplayName" -Type Success
        return $true
    }
    catch {
        Write-Host ""
        $errMsg = $_.Exception.Message
        if ($_.Exception.InnerException) {
            $errMsg += " ($($_.Exception.InnerException.Message))"
        }
        Write-UiMessage -Message "下載發生錯誤 [$DisplayName]：$errMsg" -Type Error
        Write-Host "  [提示] 已保留暫存進度檔 (.part)，排除網路問題後重新執行即可繼續下載。" -ForegroundColor DarkGray
        return $false
    }
    finally {
        if ($null -ne $fileStream) { $fileStream.Dispose() }
        if ($null -ne $netStream)  { $netStream.Dispose() }
        if ($null -ne $response)   { $response.Dispose() }
        if ($null -ne $httpClient) { $httpClient.Dispose() }
    }
}