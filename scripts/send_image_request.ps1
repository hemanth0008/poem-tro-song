$boundary = [System.Guid]::NewGuid().ToString()
$CRLF = "`r`n"

$body = New-Object System.Text.StringBuilder

# Add image file
$body.Append("--$boundary" + $CRLF)
$body.Append("Content-Disposition: form-data; name=`"image`"; filename=`"sample_poem_image.png`"" + $CRLF)
$body.Append("Content-Type: image/png" + $CRLF + $CRLF)
$body.Append(([System.Convert]::ToBase64String([System.IO.File]::ReadAllBytes(".\sample_poem_image.png"))) + $CRLF)

# Add other form fields
$formFields = @{
    style = '';
    include_vocals = '1';
    voice_id = 'en-US-JennyNeural';
    prefer_offline = '1'
}

foreach ($key in $formFields.Keys) {
    $body.Append("--$boundary" + $CRLF)
    $body.Append("Content-Disposition: form-data; name=`"$key`"" + $CRLF + $CRLF)
    $body.Append($formFields[$key] + $CRLF)
}

$body.Append("--$boundary--" + $CRLF)

$headers = @{
    "Content-Type" = "multipart/form-data; boundary=$boundary"
}

Invoke-RestMethod -Uri http://127.0.0.1:5000/api/generate_song_from_image `
    -Method POST `
    -Headers $headers `
    -Body $body.ToString() `
    -TimeoutSec 180 | ConvertTo-Json