param([Parameter(Mandatory=$true)][string]$ImagePath,[Parameter(Mandatory=$true)][string]$OutFolder)
$ErrorActionPreference='Stop'
python -X utf8 -B "$PSScriptRoot/writer-vhd-prepare.py" $ImagePath $OutFolder
if($LASTEXITCODE){throw 'VHD fixture creation failed'}
foreach($mode in @('old','canonical')){
 $path=(Resolve-Path "$OutFolder/$mode.vhd").Path
 try{
  Mount-DiskImage -ImagePath $path -StorageType VHD -Access ReadWrite -NoDriveLetter | Out-Null
  $disk=Get-DiskImage -ImagePath $path | Get-Disk
  if($disk.IsBoot -or $disk.IsSystem -or $disk.BusType -ne 'File Backed Virtual'){throw 'Unexpected virtual fixture disk'}
  Write-Host "ATTACHED_DISPOSABLE_VHD $mode number=$($disk.Number) style=$($disk.PartitionStyle)"
  Get-Partition -DiskNumber $disk.Number | Select-Object PartitionNumber,Offset,Size | Format-Table
  Update-Disk -Number $disk.Number
  Update-HostStorageCache
 }finally{
  if((Get-DiskImage -ImagePath $path).Attached){Dismount-DiskImage -ImagePath $path | Out-Null}
 }
}
Write-Host WINDOWS_GPT_VHD_REFRESH_COMPLETED

python -X utf8 -B "$PSScriptRoot/writer-vhd-check.py" $OutFolder
if($LASTEXITCODE){throw "Canonical GPT/loader regression"}
