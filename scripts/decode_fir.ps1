# Offline decoding only. Format/key reference: https://www.exploit-db.com/exploits/52143
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$outputRoot = Join-Path $projectRoot 'research\decoded'
New-Item -ItemType Directory -Force $outputRoot | Out-Null
$aes = [System.Security.Cryptography.Aes]::Create()
$aes.Key = [byte[]](0x54,0x41,0x4d,0x55,0x4c,0x31,0x32,0x33,0x34,0,0,0,0,0,0,0)
$aes.Mode = [System.Security.Cryptography.CipherMode]::ECB
$aes.Padding = [System.Security.Cryptography.PaddingMode]::None
try {
    foreach ($inputFile in Get-ChildItem -LiteralPath (Join-Path $projectRoot 'firmwares') -Recurse -Filter '*.FIR') {
        $raw = [System.IO.File]::ReadAllBytes($inputFile.FullName)
        if ([System.Text.Encoding]::ASCII.GetString($raw,16,8) -ne 'KRSELECO') { throw 'Unexpected FIR header' }
        $decoder = $aes.CreateDecryptor()
        try { $decoded = $decoder.TransformFinalBlock($raw,128,$raw.Length-128) } finally { $decoder.Dispose() }
        $outPath = Join-Path $outputRoot ($inputFile.BaseName + '.bin')
        [System.IO.File]::WriteAllBytes($outPath,$decoded)
        Write-Output "$($inputFile.Name): $($decoded.Length) decoded bytes"
    }
} finally { $aes.Dispose() }
