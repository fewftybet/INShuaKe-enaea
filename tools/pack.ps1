# Package script: whitelist-copy -> zip -> leak self-check (ASCII only for PS 5.1)
$ErrorActionPreference = 'Stop'

$root  = (Get-Item 'D:\Downloads\INShuaKe-main').FullName
$ver   = 'v1.0.1'
$name  = 'INShuaKe-enaea'
$stage = Join-Path $env:TEMP ("inshuake_pkg_" + [guid]::NewGuid().ToString('N').Substring(0,8))
$dest  = Join-Path $stage $name
$zip   = Join-Path (Split-Path $root -Parent) ("$name-$ver.zip")

$whitelist = @(
    '.gitignore',
    'README.md',
    'main.py',
    'config.example.txt',
    'requirements.txt',
    'selftest_auth.py',
    'enaea\__init__.py',
    'enaea\api.py',
    'enaea\auth.py',
    'enaea\settings.py',
    'enaea\study.py',
    'tests\test_relogin.py',
    'tools\check_hours.py',
    'tools\pack.ps1'
)
# the usage manual has a non-ASCII filename; pick any other .md in the root
Get-ChildItem -LiteralPath $root -Filter '*.md' -File |
    Where-Object { $_.Name -ne 'README.md' } |
    ForEach-Object { $whitelist += $_.Name }

New-Item -ItemType Directory -Path $dest -Force | Out-Null
$total = 0
foreach ($rel in $whitelist) {
    $src = Join-Path $root $rel
    if (-not (Test-Path -LiteralPath $src)) { Write-Host "[skip] missing: $rel"; continue }
    $target = Join-Path $dest $rel
    $dir = Split-Path $target -Parent
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    Copy-Item -LiteralPath $src -Destination $target -Force
    $len = (Get-Item -LiteralPath $target).Length
    $total += $len
    Write-Host ("[add ] {0,-26} {1,7} bytes" -f $rel, $len)
}

if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
Compress-Archive -Path $dest -DestinationPath $zip -CompressionLevel Optimal
$z = Get-Item -LiteralPath $zip
Write-Host ""
Write-Host ("ZIP : " + $z.FullName)
Write-Host ("SIZE: {0:N1} KB  (raw {1:N1} KB)" -f ($z.Length/1KB), ($total/1KB))

$verify  = Join-Path $stage 'verify'
$vroot   = Join-Path $verify $name
Expand-Archive -LiteralPath $zip -DestinationPath $verify -Force

Write-Host ""
Write-Host "=== files in package ==="
Get-ChildItem -LiteralPath $vroot -Recurse -File |
    ForEach-Object { $_.FullName.Replace($vroot + '\', '') } | Sort-Object

Write-Host ""
Write-Host "=== secret scan ==="
# patterns are read from the real config.txt at build time, so this script holds no secrets itself
# generic "raw cookie string" patterns (name + '=' only; bare names appear legitimately in code)
$patterns = @(('ASUS' + 'S='), ('acw' + '_tc='), ('JSES' + 'SIONID='))
$cfgPath = Join-Path $root 'config.txt'
if (Test-Path -LiteralPath $cfgPath) {
    $cfg = Get-Content -LiteralPath $cfgPath -Raw -Encoding UTF8
    foreach ($m in [regex]::Matches($cfg, '(?m)^\s*(USERNAME|PASSWORD)\s*=\s*(.+)$')) {
        $v = $m.Groups[2].Value.Trim()
        if ($v.Length -ge 6) { $patterns += $v }
    }
    $cm = [regex]::Match($cfg, '(?m)^\s*COOKIE\s*=\s*(.+)$')
    if ($cm.Success) {
        foreach ($vm in [regex]::Matches($cm.Groups[1].Value, '"value"\s*:\s*"([^"]{12,})"')) {
            $patterns += $vm.Groups[1].Value
        }
    }
}
$leak = 0
Get-ChildItem -LiteralPath $vroot -Recurse -File | ForEach-Object {
    $hits = Select-String -LiteralPath $_.FullName -Pattern $patterns -SimpleMatch -ErrorAction SilentlyContinue
    if ($hits) {
        $leak++
        Write-Host ("[LEAK] {0}: {1} hit(s)" -f $_.Name, @($hits).Count)
    }
}
if ($leak -eq 0) { Write-Host ("[OK] no phone / password / cookie / ticket found ({0} patterns)" -f $patterns.Count) }

Write-Host ""
Write-Host "=== exclusion check ==="
foreach ($bad in @('config.txt', 'courses.db', '__pycache__', 'plan_1080_courses.txt')) {
    $hit = Get-ChildItem -LiteralPath $vroot -Recurse -Force -ErrorAction SilentlyContinue |
           Where-Object { $_.Name -eq $bad }
    if ($hit) { Write-Host ("[FAIL] still contains: " + $bad) } else { Write-Host ("[OK] excluded: " + $bad) }
}

Write-Host ""
Write-Host ("SHA256: " + (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash)
Remove-Item -LiteralPath $stage -Recurse -Force
Write-Host "temp cleaned"
