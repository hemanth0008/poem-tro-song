import torch
from diffusers import AudioLDM2Pipeline

def warmup_audioldm2():
    """
    Prefetches the AudioLDM2 model to the cache.
    Only runs if a CUDA-enabled GPU is available.
    """
    if torch.cuda.is_available():
        print("CUDA is available. Prefetching AudioLDM2 model...")
        try:
            device = "cuda"
            pipe = AudioLDM2Pipeline.from_pretrained("cvssp/audioldm2").to(device)
            print("AudioLDM2 model prefetched successfully.")
        except Exception as e:
            print(f"An error occurred while prefetching the model: {e}")
    else:
        print("CUDA not available. Skipping model prefetching.")

if __name__ == "__main__":
    warmup_audioldm2()
