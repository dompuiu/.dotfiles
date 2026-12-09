<#
.SYNOPSIS
  Install or update the software the dotfiles need on Windows.

.DESCRIPTION
  Tries each source in order: winget first, then mise for Node, Python,
  Rust, herdr, tuios, opencode, tree-sitter, rtk and plannotator-tui, and
  hand-installs only the last resort (PowerShell 7, tuicr, plannotator), the
  FiraCode Nerd Font and the pnpx agent skills.
  Node, Python, Rust and fnm previously installed with winget are removed so
  there is one copy. Safe to re-run: missing tools are installed and
  installed ones are upgraded.

  Not handled here: LazyVim (the Neovim config in this repo) and zi (installed
  by .config/zsh/.zshrc, so run bin/install-software inside WSL).

.PARAMETER InstallOnly
  Install what is missing; leave installed tools alone (also skips the winget
  uninstalls below).

.PARAMETER SkipOptional
  Skip the optional tools (pnpm, Rust via mise).

.PARAMETER SkipSkills
  Skip the agent skills (including Understand-Anything).

.PARAMETER SkipFont
  Do not install the FiraCode Nerd Font.

.PARAMETER WithWsl
  After the Windows install, run bin/install-software inside the default WSL
  distribution.

.EXAMPLE
  .\bin\install-software.ps1

.EXAMPLE
  powershell.exe -NoProfile -File .\bin\install-software.ps1
  Bootstrap from Windows PowerShell 5.1, for when pwsh itself cannot start.

.EXAMPLE
  .\bin\install-software.ps1 -WhatIf
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [switch]$InstallOnly,
    [switch]$SkipOptional,
    [switch]$SkipSkills,
    [switch]$SkipFont,
    [switch]$WithWsl
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
# Windows PowerShell 5.1 renders a progress record per read, turning the 110 MB
# PowerShell archive from ~4 s into minutes. This is the bootstrap script, so it
# is usually run by 5.1; keep the bar off.
$ProgressPreference = 'SilentlyContinue'

$onWindows = $true
if (Get-Variable -Name IsWindows -ErrorAction SilentlyContinue) { $onWindows = $IsWindows }
if (-not $onWindows) {
    throw 'This script is for Windows. Use bin/install-software on macOS or Linux.'
}

if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    throw 'winget was not found. Install App Installer from the Microsoft Store, then run this again.'
}

$script:Ok = New-Object Collections.Generic.List[string]
$script:Failed = New-Object Collections.Generic.List[string]

function Invoke-Action {
    param([string]$Description, [scriptblock]$Action)
    if ($WhatIfPreference) { Write-Host "would: $Description"; return }
    Write-Host "==> $Description"
    try {
        & $Action
        $script:Ok.Add($Description)
    } catch {
        $script:Failed.Add($Description)
        Write-Warning "Failed: $Description - $($_.Exception.Message)"
    }
}

function Invoke-Native {
    param([string]$Description, [string]$FilePath, [string[]]$Arguments = @())
    if ($WhatIfPreference) { Write-Host "would: $Description"; return }
    Write-Host "==> $Description"
    try {
        & $FilePath @Arguments
        $code = $LASTEXITCODE
    } catch {
        $script:Failed.Add($Description)
        Write-Warning "Failed: $Description - $($_.Exception.Message)"
        return
    }
    if ($code -ne 0) {
        $script:Failed.Add($Description)
        Write-Warning "Failed: $Description (exit $code)"
    } else {
        $script:Ok.Add($Description)
    }
}

function Invoke-Winget {
    param([string]$Description, [string[]]$Arguments)
    if ($WhatIfPreference) { Write-Host "would: winget $($Arguments -join ' ')"; return }
    Write-Host "==> winget $($Arguments -join ' ')"
    try {
        $output = & winget @Arguments 2>&1 | ForEach-Object { "$_" }
        $code = $LASTEXITCODE
    } catch {
        $script:Failed.Add($Description)
        Write-Warning "Failed: $Description - $($_.Exception.Message)"
        return
    }
    if ($code -eq 0) { $script:Ok.Add($Description); return }
    # winget returns an error when there is simply nothing to upgrade.
    if (($output -join "`n") -match 'No applicable upgrade|No available upgrade|No newer package|already installed|not installed') {
        Write-Host "OK: $Description (nothing to do)"
        $script:Ok.Add($Description)
        return
    }
    $script:Failed.Add($Description)
    Write-Warning "Failed: $Description (exit $code)"
    $output | Select-Object -Last 8 | ForEach-Object { Write-Host "  $_" }
}

# `winget list --id` costs about a second per call and the run probes ~20
# packages, so take one full listing and reuse it. Rows are not truncated when
# the output is redirected, and every Id is asked about at most once per run.
$script:WingetInventory = $null
function Test-Winget {
    param([string]$Id)
    if ($null -eq $script:WingetInventory) {
        $script:WingetInventory = @(& winget list --accept-source-agreements --disable-interactivity 2>&1 | ForEach-Object { "$_" })
    }
    if ($script:WingetInventory -match '^Name\s+Id\s+Version') {
        return [bool]($script:WingetInventory -match [regex]::Escape($Id))
    }
    $output = & winget list --id $Id -e --accept-source-agreements 2>&1 | ForEach-Object { "$_" }
    return [bool]($output -match [regex]::Escape($Id))
}

function Ensure-Winget {
    param([string]$Id, [string]$Name = $Id)
    if (Test-Winget $Id) {
        if ($InstallOnly) { Write-Host "OK: $Name (installed)"; return }
        Invoke-Winget "upgrade $Name" @(
            'upgrade', '--id', $Id, '-e', '--include-unknown',
            '--accept-source-agreements', '--accept-package-agreements',
            '--silent', '--disable-interactivity')
    } else {
        Invoke-Winget "install $Name" @(
            'install', '--id', $Id, '-e',
            '--accept-source-agreements', '--accept-package-agreements',
            '--silent', '--disable-interactivity')
    }
}

function Remove-Winget {
    param([string]$Id, [string]$Name = $Id)
    if (-not (Test-Winget $Id)) { return }
    if ($InstallOnly) {
        Write-Host "OK: $Name stays (install-only)"
        return
    }
    Invoke-Winget "uninstall $Name" @('uninstall', '--id', $Id, '-e', '--silent', '--disable-interactivity')
}

# winget updates the machine/user PATH, but this process keeps its old copy.
function Update-SessionPath {
    $machine = [Environment]::GetEnvironmentVariable('PATH', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('PATH', 'User')
    $parts = New-Object Collections.Generic.List[string]
    foreach ($entry in ((@($machine, $user, $env:PATH) -join ';').Split(';'))) {
        if (-not $entry -or $parts.Contains($entry)) { continue }
        $parts.Add($entry)
    }
    $env:PATH = $parts -join ';'
}

# Add a directory to the user PATH, keeping %VARIABLES% unexpanded.
function Add-UserPath {
    param([string]$Directory)
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
    try {
        $raw = [string]$key.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        $listed = $raw -split ';' | Where-Object { $_.Trim().TrimEnd('\') -ieq $Directory.TrimEnd('\') }
        if (-not $listed) {
            $kind = if ($key.GetValueNames() -contains 'Path') {
                $key.GetValueKind('Path')
            } else {
                [Microsoft.Win32.RegistryValueKind]::ExpandString
            }
            $value = if ($raw) { "$($raw.TrimEnd(';'));$Directory" } else { $Directory }
            $key.SetValue('Path', $value, $kind)
        }
    } finally {
        $key.Close()
    }
    if (($env:PATH -split ';') -notcontains $Directory) { $env:PATH = "$env:PATH;$Directory" }
}

function Get-MiseDataDir {
    if ($env:MISE_DATA_DIR) { return $env:MISE_DATA_DIR }
    return (Join-Path $env:LOCALAPPDATA 'mise')
}

# mise puts its shims here; the shell profile adds this too.
function Update-MisePath {
    $shims = Join-Path (Get-MiseDataDir) 'shims'
    if (Test-Path $shims) { Add-UserPath $shims }
}

function Ensure-MiseTool {
    param([string]$Tool, [string]$Command = $Tool)
    if ($InstallOnly -and (Get-Command $Command -ErrorAction SilentlyContinue)) {
        Write-Host "OK: $Tool (installed)"
        return
    }
    Invoke-Native "mise use -g $Tool@latest" 'mise' @('use', '-g', "$Tool@latest")
}

# curl.exe ships with Windows 10 1803+ and is one native call, so the download
# costs the same under 5.1 and 7. Returns nothing; throws on a failed transfer.
function Save-RemoteFile {
    param([string]$Uri, [string]$Path)
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (-not (Test-Path $curl)) { $curl = 'curl.exe' }
    & $curl --fail --location --silent --show-error --output $Path $Uri
    if ($LASTEXITCODE -ne 0) { throw "curl exited $LASTEXITCODE while downloading $Uri" }
}

function Get-LatestReleaseAsset {
    param([string]$Repository, [string]$Pattern)
    $release = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repository/releases/latest" -Headers @{ 'User-Agent' = 'dotfiles-install-software' }
    $asset = $release.assets | Where-Object { $_.name -like $Pattern } | Select-Object -First 1
    if (-not $asset) { throw "no release asset matched '$Pattern' in $Repository $($release.tag_name)" }
    return $asset
}

# winget only ships PowerShell 7 as an MSIX bundle now, and the latest
# releases have no MSI (7.7 dropped it). An MSIX install lands in
# C:\Program Files\WindowsApps with a 0-byte App Execution Alias on PATH,
# which is not a PE image (herdr's pane shell detection falls back to
# powershell.exe), and the package payload cannot be spawned at all: a
# junction to it fails with ERROR_ACCESS_DENIED, because WindowsApps only
# allows AppX activation. Install the release ZIP into a normal directory
# instead, so there is a real pwsh.exe on a path every tool can execute.
# Re-run to update it after a new release.
function Ensure-Pwsh {
    $link = Join-Path $env:LOCALAPPDATA 'Programs\PowerShell\7'
    $exe = Join-Path $link 'pwsh.exe'
    $msi = Join-Path $env:ProgramFiles 'PowerShell\7\pwsh.exe'

    if (Test-Path $msi) {
        Write-Host 'OK: PowerShell 7 (MSI install)'
        Invoke-Action "add $(Split-Path $msi) to PATH" { Add-UserPath (Split-Path $msi) }
        return
    }

    # A junction into WindowsApps (what older versions of this script made)
    # answers Test-Path for pwsh.exe but cannot be executed, so it counts as
    # not installed and gets replaced.
    $entry = Get-Item $link -ErrorAction SilentlyContinue
    $installed = $null
    if ($entry -and $entry.LinkType -ne 'Junction' -and (Test-Path $exe)) {
        $installed = (Get-Item $exe).VersionInfo.ProductVersion
    }

    if ($installed -and $InstallOnly) {
        Write-Host "OK: PowerShell 7 $installed (installed)"
        Invoke-Action "add $link to PATH" { Add-UserPath $link }
        return
    }

    Invoke-Action "install/update PowerShell 7 into $link" {
        $asset = Get-LatestReleaseAsset -Repository 'PowerShell/PowerShell' -Pattern '*-win-x64.zip'
        $version = ($asset.name -replace '^PowerShell-', '') -replace '-win-x64\.zip$', ''
        if ($installed -and ($installed -split '-')[0] -eq $version) {
            Write-Host "OK: PowerShell 7 $installed (installed)"
            Add-UserPath $link
            return
        }

        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $tmp = Join-Path ([IO.Path]::GetTempPath()) "pwsh-$PID"
        New-Item -ItemType Directory -Force $tmp | Out-Null
        try {
            $archive = Join-Path $tmp 'pwsh.zip'
            Save-RemoteFile -Uri $asset.browser_download_url -Path $archive
            Unblock-File $archive
            $unpacked = Join-Path $tmp 'pwsh'
            Expand-Archive -Path $archive -DestinationPath $unpacked -Force
            if (-not (Test-Path (Join-Path $unpacked 'pwsh.exe'))) { throw 'pwsh.exe was not in the archive' }
            # Extracted files inherit the zone mark; SmartScreen stalls the first spawn.
            Get-ChildItem $unpacked -Recurse -File | Unblock-File

            New-Item -ItemType Directory -Force (Split-Path $link) | Out-Null
            if ($entry -and $entry.LinkType -eq 'Junction') {
                # Directory.Delete drops the junction itself, never the package it points at.
                [IO.Directory]::Delete($link)
            } elseif (Test-Path $link) {
                # Real directory now, so recursing is safe.
                Remove-Item -Recurse -Force $link
            }
            Move-Item -LiteralPath $unpacked -Destination $link
        } finally {
            Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
        }
        Add-UserPath $link
    }
}

function Ensure-Tuicr {
    $destination = Join-Path $env:LOCALAPPDATA 'Programs\tuicr'
    if ((Test-Path (Join-Path $destination 'tuicr.exe')) -and $InstallOnly) {
        Write-Host 'OK: tuicr (installed)'
        return
    }
    Invoke-Action 'install/update tuicr' {
        $asset = Get-LatestReleaseAsset -Repository 'agavra/tuicr' -Pattern '*x86_64-pc-windows-msvc.zip'
        $tmp = Join-Path ([IO.Path]::GetTempPath()) "tuicr-$PID"
        New-Item -ItemType Directory -Force $tmp | Out-Null
        try {
            $archive = Join-Path $tmp 'tuicr.zip'
            Save-RemoteFile -Uri $asset.browser_download_url -Path $archive
            Expand-Archive -Path $archive -DestinationPath $tmp -Force
            $found = Get-ChildItem -Path $tmp -Recurse -Filter 'tuicr.exe' | Select-Object -First 1
            if (-not $found) { throw 'tuicr.exe was not in the archive' }
            New-Item -ItemType Directory -Force $destination | Out-Null
            Copy-Item -LiteralPath $found.FullName -Destination (Join-Path $destination 'tuicr.exe') -Force
        } finally {
            Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
        }
        Add-UserPath $destination
    }
}

function Ensure-Plannotator {
    $installDir = Join-Path $env:LOCALAPPDATA 'plannotator'
    if ((Test-Path (Join-Path $installDir 'plannotator.exe')) -and $InstallOnly) {
        Write-Host 'OK: plannotator (installed)'
        return
    }
    Invoke-Action 'install/update plannotator' {
        # The official installer checksums the release binary and is the
        # supported updater. -Minimal writes only the binary, no agent config.
        $script = Join-Path ([IO.Path]::GetTempPath()) "plannotator-install-$PID.ps1"
        try {
            Save-RemoteFile -Uri 'https://plannotator.ai/install.ps1' -Path $script
            Unblock-File $script
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $script -Minimal -NonInteractive
            if ($LASTEXITCODE -ne 0) { throw "installer exited $LASTEXITCODE" }
            Add-UserPath $installDir
        } finally {
            Remove-Item -Force $script -ErrorAction SilentlyContinue
        }
    }
}

function Install-NerdFont {
    param([string]$Family = 'FiraCode')
    $registryPath = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts'
    $fontDirectory = Join-Path $env:LOCALAPPDATA 'Microsoft\Windows\Fonts'

    $already = @()
    if (Test-Path $registryPath) {
        $properties = Get-ItemProperty -Path $registryPath -ErrorAction SilentlyContinue
        if ($properties) {
            $already = @($properties.PSObject.Properties | Where-Object { $_.Name -like "*$Family*Nerd*" })
        }
    }
    if ($already) {
        Write-Host "OK: $Family Nerd Font (installed)"
        return
    }

    Invoke-Action "install $Family Nerd Font" {
        $url = "https://github.com/ryanoasis/nerd-fonts/releases/latest/download/$Family.zip"
        $tmp = Join-Path ([IO.Path]::GetTempPath()) "nerdfont-$PID"
        New-Item -ItemType Directory -Force $tmp | Out-Null
        try {
            $archive = Join-Path $tmp 'font.zip'
            Save-RemoteFile -Uri $url -Path $archive
            Expand-Archive -Path $archive -DestinationPath $tmp -Force
            $fonts = @(Get-ChildItem -Path $tmp -Recurse -Filter '*.ttf')
            if ($fonts.Count -eq 0) { throw 'no .ttf files were in the archive' }

            New-Item -ItemType Directory -Force $fontDirectory | Out-Null
            if (-not (Test-Path $registryPath)) { New-Item -Path $registryPath -Force | Out-Null }
            foreach ($font in $fonts) {
                $installed = Join-Path $fontDirectory $font.Name
                Copy-Item -LiteralPath $font.FullName -Destination $installed -Force
                New-ItemProperty -Path $registryPath -Name "$($font.BaseName) (TrueType)" `
                    -Value $installed -PropertyType String -Force | Out-Null
            }

            # Make the fonts usable by programs started from this session.
            if (-not ('DotfilesFontApi' -as [type])) {
                Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class DotfilesFontApi {
    [DllImport("gdi32.dll", CharSet = CharSet.Unicode)]
    public static extern int AddFontResource(string lpFileName);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    public static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);
}
'@
            }
            foreach ($font in $fonts) {
                [void][DotfilesFontApi]::AddFontResource((Join-Path $fontDirectory $font.Name))
            }
            [void][DotfilesFontApi]::SendMessage([IntPtr]0xffff, 0x001D, [IntPtr]::Zero, [IntPtr]::Zero)
        } finally {
            Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
        }
    }
}

function Install-UnderstandAnything {
    $uaDir    = Join-Path $HOME '.understand-anything\repo'
    $uaPlugin = Join-Path $uaDir 'understand-anything-plugin'
    $uaSkills = Join-Path $uaPlugin 'skills'

    if (Test-Path (Join-Path $uaDir '.git')) {
        # Shallow checkout, so this stays cheap enough to run on every install.
        if (-not $InstallOnly) {
            Invoke-Native 'update understand-anything' 'git' @('-C', $uaDir, 'pull', '--ff-only')
        }
    } elseif (Get-Command git -ErrorAction SilentlyContinue) {
        New-Item -ItemType Directory -Force -Path (Split-Path $uaDir -Parent) | Out-Null
        Invoke-Native 'clone understand-anything' 'git' @('clone', '--depth', '1', 'https://github.com/Egonex-AI/Understand-Anything.git', $uaDir)
    } else {
        Write-Warning 'git was not found; skipping Understand-Anything.'
        return
    }

    if (-not (Test-Path $uaSkills)) {
        Write-Warning "Understand-Anything skills not found at $uaSkills; skipping."
        return
    }

    if ($WhatIfPreference) { Write-Host 'would: link the Understand-Anything skills'; return }
    Write-Host '==> skill understand-anything'
    try {
        $target = Join-Path $HOME '.agents\skills'
        New-Item -ItemType Directory -Force -Path $target | Out-Null
        # Junctions, like the upstream installer: they need no Developer Mode.
        foreach ($skill in Get-ChildItem -Path $uaSkills -Directory) {
            $link = Join-Path $target $skill.Name
            $existing = Get-Item -Force -ErrorAction SilentlyContinue $link
            if ($existing) {
                if (-not $existing.LinkType) {
                    Write-Warning "$link exists and is not a link; leaving it alone."
                    continue
                }
                $existing.Delete()
            }
            New-Item -ItemType Junction -Path $link -Target $skill.FullName | Out-Null
        }
        # The understand skill resolves the rest of the plugin (agents, scripts)
        # through this link.
        $rootLink = Join-Path $HOME '.understand-anything-plugin'
        if (-not (Test-Path $rootLink)) {
            New-Item -ItemType Junction -Path $rootLink -Target $uaPlugin | Out-Null
        }
        $script:Ok.Add('skill understand-anything')
    } catch {
        $script:Failed.Add('skill understand-anything')
        Write-Warning "Failed: skill understand-anything - $($_.Exception.Message)"
    }
}

function Install-Skills {
    if (Get-Command pnpx -ErrorAction SilentlyContinue) {
        # The trailing -y (or --force) is for the tool; pnpx's -y only skips its own prompt.
        Invoke-Native 'skill ui-ux-pro-max' 'pnpx' @('-y', 'ui-ux-pro-max-cli', 'init', '--ai', 'universal', '--global', '--force')
        Invoke-Native 'skill impeccable' 'pnpx' @('-y', 'impeccable', 'install', '--scope=global', '-y')
        Invoke-Native 'skill pstack' 'pnpx' @('-y', 'skills', 'add', 'backnotprop/pstack', '-g', '--copy', '-y', '--skill', '*')
        Invoke-Native 'skill mattpocock/skills' 'pnpx' @('-y', 'skills', 'add', 'mattpocock/skills', '-g', '-y')
        Invoke-Native 'skill addyosmani/agent-skills' 'pnpx' @('-y', 'skills', 'add', 'addyosmani/agent-skills', '-g', '-y')
        Invoke-Native 'skill plannotator-tui' 'pnpx' @('-y', 'skills', 'add', 'plannotator/herdr-annotate', '--skill', 'plannotator-tui', '-g', '-y')
        # Name the agent: without it the CLI also targets agents that cannot take a
        # global skill (PromptScript) and the run reports failures.
        Invoke-Native 'skill archify' 'pnpx' @('-y', 'skills', 'add', 'https://archify.si', '--skill', 'archify', '--skill', 'archify-pr', '--agent', 'opencode', '-g', '--copy', '-y')
        # archify ships its own doctor; it checks the copied renderers and assets.
        $archifyDoctor = Join-Path $HOME '.agents\skills\archify\bin\archify.mjs'
        if (Test-Path $archifyDoctor) {
            Invoke-Native 'archify doctor' 'node' @($archifyDoctor, 'doctor')
        }
    } else {
        Write-Warning 'pnpx was not found; skipped the skills installed with it.'
    }
    Install-UnderstandAnything
    Write-Host 'awesome-design-md has no installer; copy a DESIGN.md from'
    Write-Host 'https://github.com/VoltAgent/awesome-design-md when you want one.'
}

$core = @(
    @{ Id = 'Git.Git'; Name = 'Git' },
    @{ Id = 'Neovim.Neovim'; Name = 'Neovim' },
    @{ Id = 'Starship.Starship'; Name = 'starship' },
    @{ Id = 'sharkdp.fd'; Name = 'fd' },
    @{ Id = 'junegunn.fzf'; Name = 'fzf' },
    @{ Id = 'BurntSushi.ripgrep.MSVC'; Name = 'ripgrep' },
    @{ Id = 'sharkdp.bat'; Name = 'bat' },
    @{ Id = 'eza-community.eza'; Name = 'eza' },
    @{ Id = 'ajeetdsouza.zoxide'; Name = 'zoxide' },
    @{ Id = 'JesseDuffield.lazygit'; Name = 'lazygit' },
    @{ Id = 'dandavison.delta'; Name = 'delta' },
    @{ Id = 'jqlang.jq'; Name = 'jq' },
    @{ Id = 'wez.wezterm'; Name = 'WezTerm' },
    @{ Id = 'jdx.mise'; Name = 'mise' }
)

$optional = @(
    @{ Id = 'pnpm.pnpm'; Name = 'pnpm' }
)

Write-Host '== Core tools (winget) =='
foreach ($package in $core) { Ensure-Winget -Id $package.Id -Name $package.Name }

if ($SkipOptional) {
    Write-Host '== Optional tools (winget) == (skipped)'
} else {
    Write-Host '== Optional tools (winget) =='
    foreach ($package in $optional) { Ensure-Winget -Id $package.Id -Name $package.Name }
}

Update-SessionPath

Write-Host '== Remove old winget copies =='
Remove-Winget 'OpenJS.NodeJS.LTS' 'Node.js (winget)'
Remove-Winget 'Python.Python.3.13' 'Python 3.13 (winget)'
Remove-Winget 'Schniz.fnm' 'fnm (winget)'
if (-not $SkipOptional) {
    Remove-Winget 'Rustlang.Rustup' 'Rustup (winget)'
}

Update-SessionPath
Update-MisePath

Write-Host '== mise tools =='
if (Get-Command mise -ErrorAction SilentlyContinue) {
    Ensure-MiseTool 'node' 'node'
    Ensure-MiseTool 'python' 'python'
    Ensure-MiseTool 'herdr'
    Ensure-MiseTool 'tuios'
    Ensure-MiseTool 'opencode'
    Ensure-MiseTool 'tree-sitter'
    Ensure-MiseTool 'rtk'
    if (-not $SkipOptional) {
        Ensure-MiseTool 'rust' 'rustc'
        # Built from crates.io by mise's cargo backend; Rust is required.
        Ensure-MiseTool 'cargo:plannotator-tui' 'plannotator-tui'
    }
    Update-MisePath
    Invoke-Native 'mise reshim' 'mise' @('reshim')
} else {
    Write-Warning 'mise was not found; skipping the mise-managed tools.'
}

Write-Host '== opencode plugins =='
if (Get-Command opencode -ErrorAction SilentlyContinue) {
    # The tracked config already declares the plugins; `opencode plugin add`
    # would rewrite opencode.jsonc and replace its symlink with a regular file.
    if (-not $InstallOnly) {
        Invoke-Native 'opencode plugin update' 'opencode' @('plugin', 'update')
    }
} else {
    Write-Warning 'opencode was not found; skipping its plugins.'
}

Write-Host '== opencode browse =='
if ((Get-Command browse -ErrorAction SilentlyContinue) -and $InstallOnly) {
    Write-Host 'OK: browse (installed)'
} elseif (Get-Command pnpm -ErrorAction SilentlyContinue) {
    Invoke-Native 'install browse' 'pnpm' @('add', '-g', '@opencode/browse')
} else {
    Write-Warning 'pnpm was not found; skipping browse.'
}
# `browse install` opens the Chrome Web Store and pairs the extension, so it
# stays a manual step. The mcp.browse entry is already in opencode.jsonc.
if (Get-Command browse -ErrorAction SilentlyContinue) {
    Write-Host "Next: run 'browse install' once to add the Chrome extension and pair it."
}

Write-Host '== rtk init =='
if (Get-Command rtk -ErrorAction SilentlyContinue) {
    Invoke-Native 'rtk init -g --opencode' 'rtk' @('init', '-g', '--opencode')
} else {
    Write-Warning 'rtk was not found; skipping rtk init.'
}

Write-Host '== Hand-installed tools =='
Ensure-Pwsh
Ensure-Tuicr
Ensure-Plannotator
Update-SessionPath

if ($SkipFont) {
    Write-Host '== Nerd Font == (skipped)'
} else {
    Write-Host '== Nerd Font =='
    Install-NerdFont
}

if ($SkipSkills) {
    Write-Host '== Agent skills == (skipped)'
} else {
    Write-Host '== Agent skills =='
    Install-Skills
}

if ($WithWsl) {
    Write-Host '== WSL =='
    if (Get-Command wsl.exe -ErrorAction SilentlyContinue) {
        $linuxCommand = 'bash "$HOME/.dotfiles/bin/install-software"'
        if ($InstallOnly) { $linuxCommand += ' --install-only' }
        if ($SkipOptional) { $linuxCommand += ' --skip-optional' }
        if ($SkipSkills) { $linuxCommand += ' --skip-skills' }
        Invoke-Native 'run bin/install-software in WSL' 'wsl.exe' @('--', 'bash', '-lc', $linuxCommand)
    } else {
        Write-Warning 'WSL was not found; skipping the Linux script.'
    }
}

Write-Host ''
if ($WhatIfPreference) {
    Write-Host 'Dry run done; nothing was changed.'
    exit 0
}

Write-Host "Done: $($script:Ok.Count) succeeded, $($script:Failed.Count) failed."
if ($script:Failed.Count -gt 0) {
    $script:Failed | ForEach-Object { Write-Host "  failed: $_" }
    exit 1
}
