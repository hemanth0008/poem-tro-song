iwr http://127.0.0.1:5000/healthz -UseBasicParsing
iwr http://127.0.0.1:5000/api/generate_song_from_text -Method Post `
  -Body @{ poem='smoke'; style='electronic'; use_diffusion='0' } `
  -ContentType 'application/x-www-form-urlencoded' -UseBasicParsing
iwr http://127.0.0.1:5000/api/generate_song_from_text -Method Post `
  -Body @{ poem='smoke'; style='electronic'; use_diffusion='1' } `
  -ContentType 'application/x-www-form-urlencoded' -UseBasicParsing
iwr http://127.0.0.1:5000/api/refine -Method Post `
  -Body @{ poem='smoke'; style='electronic'; feedback='pan guitar left 40; piano right 30; faster by 20 bpm'; use_diffusion='1' } `
  -ContentType 'application/x-www-form-urlencoded' -UseBasicParsing