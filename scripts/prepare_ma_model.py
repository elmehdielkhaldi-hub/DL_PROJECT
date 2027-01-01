"""Prepare the validated GUIDE adapter and official CPU base for llama.cpp."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import gguf
import numpy as np
from safetensors import safe_open

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / ".local/models/ma"
BASE_SHA = "626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d"


def verify(path: Path, expected: str) -> None:
    """Reject missing or altered weights before conversion or serving."""
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected SHA-256 for {path.name}")


def convert(adapter: Path, destination: Path) -> None:
    """Convert only the pinned Qwen2.5-3B GUIDE projection pairs, retaining FP32."""
    benchmark = ROOT / "experiments/results/qwen_qlora_test.json"
    hashes = json.loads(benchmark.read_text(encoding="utf-8"))["adapter_file_sha256"]
    for name in ("adapter_config.json", "adapter_model.safetensors"):
        verify(adapter / name, hashes[name])
    config = json.loads((adapter / "adapter_config.json").read_text(encoding="utf-8"))
    # These 36 layers use ordinary linear projections. GGUF maps the base tensor
    # names and reverses dimensions on disk; transposing the factors would be wrong.
    names = gguf.get_tensor_name_map(gguf.MODEL_ARCH.QWEN2, 36)
    writer = gguf.GGUFWriter(destination, "qwen2")
    writer.add_string("general.type", "adapter")
    writer.add_string("adapter.type", "lora")
    writer.add_float32("adapter.lora.alpha", config["lora_alpha"])
    expected = {}
    with safe_open(adapter / "adapter_model.safetensors", framework="numpy") as data:
        for key in data.keys():
            projection, factor = key.removeprefix("base_model.model.").split(".lora_")
            base = names.get_name(projection)
            if not base or factor not in ("A.weight", "B.weight"):
                raise ValueError(f"Unsupported projection: {key}")
            name = f"{base}.weight.lora_{factor[0].lower()}"
            tensor = data.get_tensor(key)
            expected[name] = tensor
            writer.add_tensor(name, tensor)
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file()
    writer.close()
    reader = gguf.GGUFReader(destination)
    if len(reader.tensors) != 504:
        raise ValueError("Expected 36 layers with seven LoRA pairs per layer")
    for tensor in reader.tensors:
        if not np.array_equal(tensor.data, expected.pop(tensor.name)):
            raise ValueError(f"Conversion mismatch: {tensor.name}")


def main() -> None:
    """Publish the adapter atomically after checking every converted tensor."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("adapter", type=Path)
    parser.add_argument("--adapter-only", action="store_true")
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if not args.adapter_only:
        verify(OUTPUT / "base.gguf", BASE_SHA)
    with TemporaryDirectory(dir=OUTPUT) as tmp:
        path = Path(tmp) / "adapter.gguf"
        convert(args.adapter, path)
        path.replace(OUTPUT / path.name)
    print("Verified 504 adapter tensors")


if __name__ == "__main__":
    main()
