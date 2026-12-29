"""Run inside the isolated image inference environment to verify Metal execution."""

import torch

print("PyTorch", torch.__version__)
print("MPS built:", torch.backends.mps.is_built())
print("MPS available:", torch.backends.mps.is_available())
if not torch.backends.mps.is_available():
    raise SystemExit("MPS unavailable")
values = torch.tensor([1.0, 2.0, 3.0], device="mps")
print("MPS operation:", values.square().cpu().tolist())
print("Recommended working set bytes:", torch.mps.recommended_max_memory())
