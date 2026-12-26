"""Validate GUIDE and train a single LoRA adapter on a 4-bit triage model."""

import argparse
import hashlib
import json
import re
from importlib.metadata import version
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from torch.nn import Module

LABELS = {"BenignPositive", "FalsePositive", "TruePositive"}
TARGET_FIELDS = re.compile(
    r"\b(?:BenignPositive|FalsePositive|TruePositive|IncidentGrade|Grade)\b", re.I
)


def file_hash(path: Path) -> str:
    """Return the SHA-256 of an artifact without loading it into memory."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare_examples(data: Path, prompt_file: Path) -> tuple[dict, dict]:
    """Validate train/val against the manifest and format TRL prompt-completion pairs.

    Reject duplicate incident IDs and target labels exposed in the incident text.
    Return the prepared examples and metadata without opening the test split.
    """
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    prompt = json.loads(prompt_file.read_text(encoding="utf-8"))
    if "{text}" not in prompt["user_template"]:
        raise ValueError("The triage prompt must include a {text} placeholder.")
    seen: set[str] = set()
    texts: dict[str, set[str]] = {"train": set(), "val": set()}
    examples: dict[str, list[dict]] = {"train": [], "val": []}
    hashes: dict[str, str] = {}

    for split in examples:
        path = data / f"{split}.jsonl"
        hashes[path.name] = file_hash(path)
        if hashes[path.name] != manifest["files"][path.name]["sha256"].lower():
            raise ValueError(f"Manifest SHA-256 does not match {path.name}.")
        with path.open(encoding="utf-8") as stream:
            for number, line in enumerate(stream, start=1):
                row = json.loads(line)
                uid, text, label = row["uid"], row["text"], row["label"]
                if row["split"] != split or not isinstance(uid, str) or not uid.strip():
                    raise ValueError(
                        f"Invalid split or incident ID in {path.name}:{number}."
                    )
                if uid in seen:
                    raise ValueError(f"Duplicate incident ID in {path.name}:{number}.")
                if (
                    label not in LABELS
                    or not text.strip()
                    or TARGET_FIELDS.search(text)
                ):
                    raise ValueError(
                        f"Invalid label or incident text in {path.name}:{number}."
                    )
                seen.add(uid)
                texts[split].add(text)
                examples[split].append(
                    {
                        "prompt": [
                            {"role": "system", "content": prompt["system"]},
                            {
                                "role": "user",
                                "content": prompt["user_template"].format(text=text),
                            },
                        ],
                        "completion": [
                            {
                                "role": "assistant",
                                "content": json.dumps({"triage": label}),
                            }
                        ],
                    }
                )
        if not examples[split]:
            raise ValueError(f"No training examples found in {path.name}.")

    summary = {
        "rows": {split: len(rows) for split, rows in examples.items()},
        "distinct_val_texts_also_in_train": len(texts["val"] & texts["train"]),
        "split_sha256": hashes,
        "prompt_sha256": file_hash(prompt_file),
    }
    return examples, summary


def restore_fp32_trainable_parameters(model: "Module") -> None:
    """Keep trainable parameters in FP32 for FP16 gradient scaling."""
    for parameter in model.parameters():
        if parameter.requires_grad:
            parameter.data = parameter.data.float()


def train(args: argparse.Namespace, examples: dict, summary: dict) -> None:
    """Run single-GPU QLoRA and save the adapter and reproducibility metadata."""
    import torch
    from datasets import Dataset
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        set_seed,
    )
    from trl import SFTConfig, SFTTrainer

    if torch.cuda.device_count() != 1:
        raise RuntimeError(
            "Expose one CUDA GPU, for example with CUDA_VISIBLE_DEVICES=0."
        )
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        raise ValueError("Choose an empty output directory for this run.")

    set_seed(args.seed)
    tokenizer = AutoTokenizer.from_pretrained(args.model, revision=args.model_revision)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    for split, rows in examples.items():
        for number, row in enumerate(rows, start=1):
            messages = row["prompt"] + row["completion"]
            length = len(
                tokenizer.apply_chat_template(
                    messages, tokenize=True, return_dict=False
                )
            )
            # Leave room for the end token added by TRL when the template omits it.
            if length + 1 > args.max_length:
                raise ValueError(
                    f"{split}:{number} exceeds the token budget of {args.max_length}."
                )

    bf16 = (
        torch.cuda.get_device_capability(0)[0] >= 8 and torch.cuda.is_bf16_supported()
    )
    dtype = torch.bfloat16 if bf16 else torch.float16
    quantization = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=dtype,
    )
    model = AutoModelForCausalLM.from_pretrained(
        args.model,
        revision=args.model_revision,
        quantization_config=quantization,
        dtype=dtype,
        device_map={"": 0},
    )
    model.config.use_cache = False
    checkpointing = {"use_reentrant": False}
    model = prepare_model_for_kbit_training(
        model, gradient_checkpointing_kwargs=checkpointing
    )
    model = get_peft_model(
        model,
        LoraConfig(
            r=args.rank,
            lora_alpha=2 * args.rank,
            lora_dropout=0.05,
            target_modules="all-linear",
            task_type="CAUSAL_LM",
        ),
    )
    trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        train_dataset=Dataset.from_list(examples["train"]),
        eval_dataset=Dataset.from_list(examples["val"]),
        args=SFTConfig(
            output_dir=str(args.output_dir),
            completion_only_loss=True,
            # The token budget is checked above to prevent truncating the target JSON.
            max_length=None,
            gradient_checkpointing=True,
            gradient_checkpointing_kwargs=checkpointing,
            per_device_train_batch_size=1,
            per_device_eval_batch_size=1,
            gradient_accumulation_steps=8,
            num_train_epochs=args.epochs,
            max_steps=args.max_steps,
            learning_rate=args.learning_rate,
            bf16=bf16,
            fp16=not bf16,
            seed=args.seed,
            logging_steps=10,
            save_strategy="no",
            report_to="none",
        ),
    )
    if not bf16:
        # TRL 0.26.2 casts quantized adapters to BF16 during initialization.
        # Restore FP32 before the optimizer is created for Tesla T4 and other FP16 GPUs.
        restore_fp32_trainable_parameters(trainer.model)
    metrics = trainer.train().metrics
    validation = trainer.evaluate()
    trainer.save_model()
    tokenizer.save_pretrained(args.output_dir)
    metadata = {
        **summary,
        "dataset_revision": args.dataset_revision,
        "base_model": args.model,
        "base_model_revision": args.model_revision,
        "script_sha256": file_hash(Path(__file__)),
        "configuration": vars(args),
        "libraries": {
            name: version(name)
            for name in (
                "torch",
                "transformers",
                "trl",
                "datasets",
                "peft",
                "bitsandbytes",
                "accelerate",
            )
        },
        "gpu": torch.cuda.get_device_name(0),
        "compute_dtype": str(dtype),
        "train_metrics": metrics,
        "validation_metrics": validation,
    }
    (args.output_dir / "run.json").write_text(
        json.dumps(metadata, indent=2, default=str) + "\n", encoding="utf-8"
    )


def main() -> None:
    """Select data-only validation or a QLoRA run with explicit model and data revisions."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data", type=Path, default=Path("datasets/processed/guide_v1")
    )
    parser.add_argument("--prompt", type=Path, required=True)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--model")
    parser.add_argument("--model-revision")
    parser.add_argument("--dataset-revision")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/guide-qlora"))
    parser.add_argument("--max-length", type=int, default=512)
    parser.add_argument("--rank", type=int, default=16)
    parser.add_argument("--epochs", type=float, default=1.0)
    parser.add_argument("--max-steps", type=int, default=-1)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if not args.validate_only:
        if not args.model or any(
            not re.fullmatch(r"[a-f0-9]{40}", revision or "")
            for revision in (args.model_revision, args.dataset_revision)
        ):
            parser.error(
                "Training requires --model and full model and dataset commit SHAs."
            )
        if min(args.max_length, args.rank, args.epochs, args.learning_rate) <= 0:
            parser.error(
                "Token budget, rank, epochs and learning rate must be positive."
            )
    examples, summary = prepare_examples(args.data, args.prompt)
    print(json.dumps(summary, indent=2))
    if not args.validate_only:
        train(args, examples, summary)


if __name__ == "__main__":
    main()
