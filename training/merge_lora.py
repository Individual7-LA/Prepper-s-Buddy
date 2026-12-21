import sys

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from train import CHAT_TEMPLATE

base, lora, out = sys.argv[1:4]
torch.set_num_threads(1)
tokenizer = AutoTokenizer.from_pretrained(base)
tokenizer.chat_template = CHAT_TEMPLATE
model = AutoModelForCausalLM.from_pretrained(base, dtype=torch.bfloat16)
model = PeftModel.from_pretrained(model, lora).merge_and_unload().to(torch.bfloat16)
model.save_pretrained(out, safe_serialization=True)
tokenizer.save_pretrained(out)
print("saved", out)
