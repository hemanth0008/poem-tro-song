$env:USE_DIFFUSION_MUSIC='1'
$env:DIFFUSION_MODEL='audioldm2'
$env:DIFFUSION_TIMEOUT_SEC='25'
$env:CPU_DIFFUSION_PROFILE='conservative'
$env:DIFFUSION_CPU_STEPS='10'
$env:DIFFUSION_CPU_SECONDS='8'
$env:SOUNDFONT_PATH="$PWD\src\assets\soundfonts\GM.sf2"
$env:MAX_VOCAL_DURATION_SEC='45'
$env:VOCAL_SEC_PER_LINE='5.5'
$env:VOCAL_MAX_SEC='140'
$env:FORCE_FULL_SONG_SEC='0'
$env:PREFER_OFFLINE_VOICES='0'
$env:USE_MELODY_SINGER='0'
# Ensure Tesseract is available on PATH for pytesseract
$env:Path = "$env:Path;C:\Program Files\Tesseract-OCR"
python .\src\poem_song_app.py