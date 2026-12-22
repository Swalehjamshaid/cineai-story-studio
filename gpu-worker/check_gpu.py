"""Report the GPU visible to the Python environment; does not install drivers."""
try:
    import torch
except ImportError:
    raise SystemExit("PyTorch is not installed in this environment. Install the CUDA build required by your ComfyUI setup.")
print("PyTorch:", torch.__version__)
print("CUDA available:", torch.cuda.is_available())
if torch.cuda.is_available():
    for index in range(torch.cuda.device_count()):
        props = torch.cuda.get_device_properties(index)
        total_gib = props.total_memory / (1024 ** 3)
        print(f"GPU {index}: {props.name} | VRAM: {total_gib:.1f} GiB | Compute capability: {props.major}.{props.minor}")
else:
    print("No CUDA GPU visible. Wan 2.1 generation will not run at practical speed on CPU.")
