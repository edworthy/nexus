# Run on an isolated Windows 11 client. No passwords are stored.
# Example: .\windows-smoke.ps1 -Server 192.168.100.25 -Share PrivateBackups -User backupuser -Mode ReadOnly
param(
  [Parameter(Mandatory=$true)][string]$Server,
  [Parameter(Mandatory=$true)][string]$Share,
  [Parameter(Mandatory=$true)][string]$User,
  [ValidateSet('ReadOnly','ReadWrite')][string]$Mode = 'ReadOnly'
)
$ErrorActionPreference = 'Stop'
if ($Server -notmatch '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)[0-9.]+$') { throw 'Use an RFC1918 private IPv4 address' }
if ($Share -notmatch '^[A-Za-z][A-Za-z0-9_-]{2,31}$') { throw 'Invalid share name' }
if ($User -notmatch '^[a-z][a-z0-9_-]{2,31}$') { throw 'Invalid dedicated Samba user' }
$unc = "\\$Server\$Share"
$drive = 'NXQA'
$credential = Get-Credential -UserName $User -Message 'Nexus SMB QA: credentials stay on the Windows client'
$probe = "nexus_qa_$([guid]::NewGuid().ToString('N')).txt"
try {
  New-PSDrive -Name $drive -PSProvider FileSystem -Root $unc -Credential $credential -ErrorAction Stop | Out-Null
  Get-ChildItem "$($drive):\" -ErrorAction Stop | Out-Null
  Write-Host 'Authenticated SMB browse passed'
  $path = "$($drive):\$probe"
  if ($Mode -eq 'ReadWrite') {
    $expected = "Nexus temporary SMB QA $(Get-Date -Format o)"
    Set-Content -LiteralPath $path -Value $expected -NoNewline -ErrorAction Stop
    $actual = Get-Content -LiteralPath $path -Raw -ErrorAction Stop
    if ($actual -ne $expected) { throw 'Readback differs; expected exact contents' }
    Remove-Item -LiteralPath $path -Force -ErrorAction Stop
    Write-Host 'Authenticated write/read/delete passed'
  } else {
    $unexpected = $false
    try { Set-Content -LiteralPath $path -Value 'MUST FAIL' -ErrorAction Stop; $unexpected = $true }
    catch [System.UnauthorizedAccessException] { Write-Host 'Read-only write correctly denied' }
    catch [System.IO.IOException] { Write-Host 'Read-only write failed; also verify NT_STATUS_ACCESS_DENIED from Linux' }
    if ($unexpected) {
      Remove-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
      throw 'FAIL: read-only share accepted a write'
    }
  }
  Write-Host 'PASS: Save redacted evidence and repeat after reboot; guest tests require uncached sessions'
} finally {
  Remove-PSDrive -Name $drive -Force -ErrorAction SilentlyContinue
}
