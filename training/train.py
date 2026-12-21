import argparse
import json
import math
import os
import random
import time

import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

CHAT_TEMPLATE = (
    "{% for message in messages %}"
    "{{ '<|im_start|>' + message['role'] + '\n' + message['content'] + '<|im_end|>' + '\n' }}"
    "{% endfor %}"
    "{% if add_generation_prompt %}{{ '<|im_start|>assistant\n' }}{% endif %}"
)


def encode(tokenizer, messages, max_len):
    prompt = tokenizer.apply_chat_template(messages[:-1], tokenize=False, add_generation_prompt=True)
    answer = messages[-1]["content"] + "<|im_end|>\n"
    prompt_ids = tokenizer(prompt, add_special_tokens=False)["input_ids"]
    answer_ids = tokenizer(answer, add_special_tokens=False)["input_ids"]
    ids = (prompt_ids + answer_ids)[-max_len:]
    labels = ([-100] * len(prompt_ids) + answer_ids)[-max_len:]
    return ids, labels


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--data", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "train.jsonl"))
    parser.add_argument("--out", required=True)
    parser.add_argument("--epochs", type=float, default=2)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--accumulate", type=int, default=8)
    parser.add_argument("--max-len", type=int, default=896)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--bf16", action="store_true", help="keep the base model in bf16 (much faster on CPUs with AMX)")
    args = parser.parse_args()

    torch.manual_seed(0)
    random.seed(0)
    torch.set_num_threads(args.threads)

    tokenizer = AutoTokenizer.from_pretrained(args.base)
    tokenizer.chat_template = CHAT_TEMPLATE
    model = AutoModelForCausalLM.from_pretrained(args.base, torch_dtype=torch.bfloat16 if args.bf16 else torch.float32)
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(
        r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    ))
    for parameter in model.parameters():
        if parameter.requires_grad:
            parameter.data = parameter.data.float()
    model.print_trainable_parameters()

    with open(args.data, encoding="utf8") as f:
        examples = [encode(tokenizer, json.loads(line)["messages"], args.max_len) for line in f]

    steps_total = math.ceil(len(examples) * args.epochs / args.accumulate)
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=0.0)

    def learning_rate(step):
        warmup = 20
        if step < warmup:
            return args.lr * (step + 1) / warmup
        return args.lr * 0.5 * (1 + math.cos(math.pi * (step - warmup) / max(1, steps_total - warmup)))

    order = []
    while len(order) < steps_total * args.accumulate:
        epoch_order = list(range(len(examples)))
        random.shuffle(epoch_order)
        order += epoch_order
    order = order[:steps_total * args.accumulate]

    os.makedirs(args.out, exist_ok=True)
    log = open(os.path.join(args.out, "train_log.txt"), "a")
    started = time.time()
    model.train()
    running = 0.0

    for step in range(steps_total):
        for group in optimizer.param_groups:
            group["lr"] = learning_rate(step)
        step_loss = 0.0
        for i in order[step * args.accumulate:(step + 1) * args.accumulate]:
            ids, labels = examples[i]
            out = model(input_ids=torch.tensor([ids]), labels=torch.tensor([labels]))
            (out.loss / args.accumulate).backward()
            step_loss += out.loss.item() / args.accumulate
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        optimizer.zero_grad()

        running = step_loss if step == 0 else 0.9 * running + 0.1 * step_loss
        elapsed = time.time() - started
        line = (f"step {step + 1}/{steps_total} loss {step_loss:.3f} avg {running:.3f} "
                f"lr {learning_rate(step):.2e} {elapsed / 60:.1f} min, ~{elapsed / (step + 1) * (steps_total - step - 1) / 60:.0f} min left")
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()

        if (step + 1) % 25 == 0:
            model.save_pretrained(os.path.join(args.out, "lora"))

    model.save_pretrained(os.path.join(args.out, "lora"))
    merged = model.merge_and_unload()
    merged = merged.to(torch.bfloat16)
    merged.save_pretrained(os.path.join(args.out, "merged"), safe_serialization=True)
    tokenizer.save_pretrained(os.path.join(args.out, "merged"))
    print("saved", os.path.join(args.out, "merged"))


if __name__ == "__main__":
    main()
