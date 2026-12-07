$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$payload = Get-Content -LiteralPath $env:TEMAKERIA_PRINT_PAYLOAD -Raw -Encoding UTF8 | ConvertFrom-Json
$document = New-Object System.Drawing.Printing.PrintDocument
$document.PrinterSettings.PrinterName = $payload.printer
if (-not $document.PrinterSettings.IsValid) {
    throw 'Impressora indisponivel.'
}
$document.PrintController = New-Object System.Drawing.Printing.StandardPrintController
$document.DocumentName = 'Comanda Temakeria'
$document.DefaultPageSettings.Margins = New-Object System.Drawing.Printing.Margins(8, 8, 8, 8)
$font = New-Object System.Drawing.Font('Consolas', 9)
$progress = @{ Line = 0; Remainder = '' }

$document.add_PrintPage({
    param($sender, $page)
    $bounds = $page.MarginBounds
    $height = $font.GetHeight($page.Graphics) + 2
    if ($height -gt $bounds.Height -or $bounds.Width -lt 10) {
        throw 'Tamanho de papel insuficiente.'
    }
    $y = $bounds.Top
    while ($progress.Line -lt $payload.lines.Count -and $y + $height -le $bounds.Bottom) {
        $line = if ($progress.Remainder) { $progress.Remainder } else { [string]$payload.lines[$progress.Line] }
        $length = $line.Length
        while ($length -gt 1 -and $page.Graphics.MeasureString($line.Substring(0, $length), $font).Width -gt $bounds.Width) {
            $length--
        }
        $page.Graphics.DrawString($line.Substring(0, $length), $font, [System.Drawing.Brushes]::Black, [single]$bounds.Left, [single]$y)
        $progress.Remainder = $line.Substring($length)
        if (-not $progress.Remainder) { $progress.Line++ }
        $y += $height
    }
    $page.HasMorePages = $progress.Line -lt $payload.lines.Count
})
try {
    $document.Print()
} finally {
    $font.Dispose()
    $document.Dispose()
}
