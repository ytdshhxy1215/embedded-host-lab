# Opt-in Windows protection for a single-writer checkout.
$ErrorActionPreference = 'Stop'
$root = (Get-Item -LiteralPath $PSScriptRoot).Parent.FullName
$log = Join-Path $root 'AUDIT.md'
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
if ((Get-Item -LiteralPath $log).Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'Expected AUDIT.md to be a regular file.'
}
function Add-LocalAuditDenyRule([string]$Path, [Security.AccessControl.FileSystemRights]$Rights) {
    $acl = Get-Acl -LiteralPath $Path
    $rule = [Security.AccessControl.FileSystemAccessRule]::new($sid, $Rights, 'Deny')
    $acl.AddAccessRule($rule)
    Set-Acl -LiteralPath $Path -AclObject $acl
}
# Without this non-inherited parent rule, DELETE_CHILD can override file protection.
# Other files keep their own DELETE rights.
Add-LocalAuditDenyRule $root 'DeleteSubdirectoriesAndFiles'
Add-LocalAuditDenyRule $log 'WriteData,Delete'
