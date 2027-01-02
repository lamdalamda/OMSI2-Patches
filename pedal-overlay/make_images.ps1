# Draws the overlay's pictures into pedal_overlay\img, at 3 times their size on a 1080p screen.
# powershell -ExecutionPolicy Bypass -File make_images.ps1
Add-Type -AssemblyName System.Drawing
$out = Join-Path $PSScriptRoot 'pedal_overlay\img'
New-Item -ItemType Directory -Force $out | Out-Null
$S = 3
function New-Canvas($w, $h) {
  $b = New-Object Drawing.Bitmap ([int]($w * $S)), ([int]($h * $S)), ([Drawing.Imaging.PixelFormat]::Format32bppArgb)
  $g = [Drawing.Graphics]::FromImage($b)
  $g.SmoothingMode = 'AntiAlias'; $g.PixelOffsetMode = 'HighQuality'; $g.TextRenderingHint = 'AntiAliasGridFit'
  $g.ScaleTransform($S, $S)
  return @($b, $g)
}
function Save-Canvas($c, $name) { $c[1].Dispose(); $c[0].Save((Join-Path $out "$name.png"), [Drawing.Imaging.ImageFormat]::Png); $c[0].Dispose() }
function Get-Colour($a, $hex) { $c = [Drawing.ColorTranslator]::FromHtml($hex); [Drawing.Color]::FromArgb([int]($a * 255), $c) }
function Get-Round($x, $y, $w, $h, $r) {
  $p = New-Object Drawing.Drawing2D.GraphicsPath
  $d = 2 * $r
  $p.AddArc($x, $y, $d, $d, 180, 90); $p.AddArc($x + $w - $d, $y, $d, $d, 270, 90)
  $p.AddArc($x + $w - $d, $y + $h - $d, $d, $d, 0, 90); $p.AddArc($x, $y + $h - $d, $d, $d, 90, 90); $p.CloseFigure(); $p
}

# Pedal bars: 8 x 58, one picture a level. From 90 % (level 52) the red ones are used.
$n = 58
foreach ($b in @(@('clutch', '#378ADD', 0), @('brake', '#EF9F27', 0), @('throttle', '#97C459', 0), @('red', '#E24B4A', 52))) {
  for ($i = $b[2]; $i -le $n; $i++) {
    $c = New-Canvas 8 $n; $g = $c[1]
    $p = Get-Round 0 0 8 $n 3
    $g.FillPath((New-Object Drawing.SolidBrush (Get-Colour .22 '#FFFFFF')), $p)
    if ($i -gt 0) {
      $g.SetClip((New-Object Drawing.RectangleF 0, ($n - $i), 8, $i))
      $g.CompositingMode = 'SourceCopy'
      $g.FillPath((New-Object Drawing.SolidBrush (Get-Colour 1 $b[1])), $p)
    }
    Save-Canvas $c ('{0}_{1:00}' -f $b[0], $i)
  }
}

# The H gate: 62 x 62, the gear engaged in the ball.
$font = New-Object Drawing.Font 'Segoe UI Semibold', 14, ([Drawing.FontStyle]::Regular), ([Drawing.GraphicsUnit]::Pixel)
$mid = New-Object Drawing.StringFormat ([Drawing.StringFormat]::GenericTypographic); $mid.Alignment = 'Center'; $mid.LineAlignment = 'Center'
$pos = @{ '1' = 11, 11; '2' = 11, 51; '3' = 31, 11; '4' = 31, 51; '5' = 51, 11; '6' = 51, 51; 'N' = 31, 31; 'R' = 51, 51 }
foreach ($k in $pos.Keys) {
  $c = New-Canvas 62 62; $g = $c[1]
  $pen = New-Object Drawing.Pen (Get-Colour .6 '#FFFFFF'), 4; $pen.StartCap = 'Round'; $pen.EndCap = 'Round'
  $gate = New-Object Drawing.Drawing2D.GraphicsPath
  foreach ($x in 11, 31, 51) { $gate.StartFigure(); $gate.AddLine($x, 11, $x, 51) }
  $gate.StartFigure(); $gate.AddLine(11, 31, 51, 31)
  $g.DrawPath($pen, $gate)
  $x, $y = $pos[$k]
  $ball = switch ($k) { 'R' { '#EF9F27' } 'N' { '#D1D1D1' } default { '#97C459' } }
  $g.FillEllipse((New-Object Drawing.SolidBrush (Get-Colour 1 $ball)), $x - 10, $y - 10, 20, 20)
  $g.DrawString($k, $font, (New-Object Drawing.SolidBrush (Get-Colour 1 '#173404')), $x, ($y - .2), $mid)
  Save-Canvas $c "gate_$k"
}

# Kneeling and parking brake, one above the other: 34 x 60. Own drawings after the usual bus symbols.
foreach ($kneel in 0, 1) { foreach ($park in 0, 1) {
  $c = New-Canvas 34 60; $g = $c[1]
  $col = if ($kneel) { Get-Colour 1 '#EF9F27' } else { Get-Colour .4 '#FFFFFF' }
  $br = New-Object Drawing.SolidBrush $col
  $a = New-Object Drawing.Drawing2D.GraphicsPath
  $a.AddPolygon([Drawing.PointF[]]@('4,12', '8,12', '8,19', '11,19', '6,25', '1,19', '4,19' | ForEach-Object { $q = $_ -split ','; New-Object Drawing.PointF ([single]$q[0]), ([single]$q[1]) }))
  $g.FillPath($br, $a)
  $st = $g.Save(); $g.TranslateTransform(23, 14); $g.RotateTransform(-5); $g.TranslateTransform(-23, -14)
  $body = New-Object Drawing.Drawing2D.GraphicsPath ([Drawing.Drawing2D.FillMode]::Alternate)
  $pts = { param($t) [Drawing.PointF[]]@($t -split ' ' | ForEach-Object { $q = $_ -split ','; New-Object Drawing.PointF ([single]$q[0]), ([single]$q[1]) }) }
  $body.AddPolygon((& $pts '15,3 19,2.3 23,2.1 27,2.3 31,3 32.5,17 32.5,23 30.5,23 30.5,25.5 27,25.5 27,23 19,23 19,25.5 15.5,25.5 15.5,23 13.5,23 13.5,17'))
  $body.AddPolygon((& $pts '16.3,5 23,4.3 29.7,5 30.7,15.5 15.3,15.5'))
  $body.AddPolygon((& $pts '15.3,19.2 18.3,19.2 18.3,21 15.3,21'))
  $body.AddPolygon((& $pts '27.7,19.2 30.7,19.2 30.7,21 27.7,21'))
  $g.FillPath($br, $body); $g.Restore($st)
  $col = if ($park) { Get-Colour 1 '#E24B4A' } else { Get-Colour .4 '#FFFFFF' }
  $pen = New-Object Drawing.Pen $col, 2.2; $pen.StartCap = 'Round'; $pen.EndCap = 'Round'; $pen.LineJoin = 'Round'
  $g.TranslateTransform(0, 34)
  $p = New-Object Drawing.Drawing2D.GraphicsPath
  $p.AddEllipse(8, 4, 18, 18)
  $p.StartFigure(); $p.AddArc(3.4, 1, 24, 24, 138, 84)
  $p.StartFigure(); $p.AddArc(6.6, 1, 24, 24, -42, 84)
  $p.StartFigure(); $p.AddLine(14.8, 18, 14.8, 8.2); $p.AddLine(14.8, 8.2, 17.4, 8.2); $p.AddArc(14.9, 8.2, 5.6, 5.6, 270, 180); $p.AddLine(17.4, 13.8, 14.8, 13.8)
  $g.DrawPath($pen, $p)
  Save-Canvas $c "state_$kneel$park"
} }
"{0} pictures, {1:n0} KB" -f (Get-ChildItem $out).Count, ((Get-ChildItem $out | Measure-Object Length -Sum).Sum / 1KB)
