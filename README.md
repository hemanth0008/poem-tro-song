# Poem-to-Song Generation System

This project provides a system for generating songs from poems.

## Server Consolidation Note

Use Flask entrypoint `src/poem_song_app.py`. `src/app.py` (FastAPI) is legacy; do not run in production.

## GPU Support

### NVIDIA (CUDA)
For NVIDIA GPUs, install the appropriate PyTorch version with CUDA support. See the PyTorch website for instructions.

### AMD GPUs
For AMD GPUs, `torch-directml` can be used as a backend. However, diffusion with AudioLDM2 may still fall back to CPU depending on driver and model compatibility.

## CPU Diffusion Profiles
You can control the CPU-based diffusion process with the following environment variables:
- `CPU_DIFFUSION_PROFILE`: Set to `fast`, `medium`, or `slow` to control the quality and generation time trade-off.
- `DIFFUSION_CPU_STEPS`: Number of diffusion steps to run on the CPU.
- `DIFFUSION_CPU_SECONDS`: Maximum number of seconds to run the diffusion process on the CPU.
- `DIFFUSION_TIMEOUT_SEC`: Timeout for the entire diffusion process.

## Force Full Song Generation
To force the generation of a full-length song, you can use the `FORCE_FULL_SONG_SEC` environment variable. This will override the default song length and generate a song of the specified duration in seconds.
