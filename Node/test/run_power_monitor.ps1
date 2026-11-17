$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$outputDirectory = Join-Path $projectRoot '.pio/build/host'
New-Item -ItemType Directory -Force -Path $outputDirectory | Out-Null
$executable = Join-Path $outputDirectory 'test_power_monitor.exe'
$scenarios = @('positive', 'negative', 'zero', 'missing', 'timeout', 'rollover',
    'bus_failure', 'shunt_failure', 'config_failure', 'disconnect', 'write_failure',
    'shunt_limit', 'negative_limit', 'bus_limit', 'reset')

foreach ($shunt in @('0.1f', '0.2f')) {
    & g++ -std=c++11 -Wall -Wextra -Werror "-DC3_INA219_SHUNT_OHMS=$shunt" `
        -I (Join-Path $PSScriptRoot 'host') -I (Join-Path $projectRoot 'include') `
        (Join-Path $projectRoot 'src/power_monitor.cpp') `
        (Join-Path $PSScriptRoot 'host/test_power_monitor.cpp') -o $executable
    if ($LASTEXITCODE -ne 0) { throw 'Power monitor test compilation failed' }
    foreach ($scenario in $scenarios) {
        & $executable $scenario
        if ($LASTEXITCODE -ne 0) { throw "Power monitor test failed: $scenario ($shunt)" }
    }
}
