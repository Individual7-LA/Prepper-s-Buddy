import gc
import sys
import time
import zipfile

import jax
import jax.numpy as jnp
import numpy as np

from zfq.model import apply_rope, rms_norm, weight_name
from zfq.quantize import CONTEXT, HESSIAN_GROUP, NUM_CALIBRATION
from zfq.weights import load_hf

model_dir, token_file, out = sys.argv[1:4]
tensors, config = load_hf(model_dir)
for key in list(tensors):
    tensors[key] = tensors[key].astype(np.float16) if tensors[key].ndim == 2 else tensors[key]
gc.collect()

num_heads, num_kv_heads = config["num_attention_heads"], config["num_key_value_heads"]
head_dim, eps, theta = config["head_dim"], config["rms_norm_eps"], config.get("rope_theta", 1e6)

tokens = np.fromfile(token_file, np.int32)
sequences = tokens[: (tokens.size // CONTEXT) * CONTEXT].reshape(-1, CONTEXT)[:NUM_CALIBRATION]
x = jnp.asarray(tensors["model.embed_tokens.weight"].astype(np.float32)[sequences])
batch, num_tokens = sequences.shape
causal_mask = jnp.tril(jnp.ones((num_tokens, num_tokens), bool))


@jax.jit
def layer_forward(p, x):
    captured = {}

    def linear(activations, name):
        captured[name] = activations
        return activations @ p[name].T

    normed = rms_norm(x, p["in_norm"], eps)
    q = linear(normed, "q_proj").reshape(batch, num_tokens, num_heads, head_dim)
    q = apply_rope(rms_norm(q, p["q_norm"], eps), theta)
    k = linear(normed, "k_proj").reshape(batch, num_tokens, num_kv_heads, head_dim)
    k = apply_rope(rms_norm(k, p["k_norm"], eps), theta)
    v = linear(normed, "v_proj").reshape(batch, num_tokens, num_kv_heads, head_dim)
    group_size = num_heads // num_kv_heads
    k = jnp.repeat(k, group_size, 2)
    v = jnp.repeat(v, group_size, 2)
    scores = jnp.einsum("bqhd,bkhd->bhqk", q, k) / np.sqrt(head_dim)
    scores = jnp.where(causal_mask, scores, -1e30)
    attention = jax.nn.softmax(scores, -1)
    attended = jnp.einsum("bhqk,bkhd->bqhd", attention, v).reshape(batch, num_tokens, num_heads * head_dim)
    x = x + linear(attended, "o_proj")
    normed = rms_norm(x, p["post_norm"], eps)
    gated = jax.nn.silu(linear(normed, "gate_proj")) * linear(normed, "up_proj")
    x = x + linear(gated, "down_proj")
    hessians = {}
    for name, group in (("q_proj", "attn_in"), ("gate_proj", "mlp_in"), ("o_proj", "o"), ("down_proj", "down")):
        a = captured[name].reshape(-1, captured[name].shape[-1])
        hessians[group] = a.T @ a
    return x, hessians


start = time.time()
with zipfile.ZipFile(out, "w", allowZip64=True) as archive:
    def save(key, array):
        with archive.open(key + ".npy", "w", force_zip64=True) as f:
            np.lib.format.write_array(f, np.asarray(array))

    for layer in range(config["num_hidden_layers"]):
        prefix = f"model.layers.{layer}."
        p = {linear: jnp.asarray(tensors.pop(weight_name(layer, linear)).astype(np.float32))
             for linear in ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")}
        p["in_norm"] = jnp.asarray(tensors[prefix + "input_layernorm.weight"], jnp.float32)
        p["post_norm"] = jnp.asarray(tensors[prefix + "post_attention_layernorm.weight"], jnp.float32)
        p["q_norm"] = jnp.asarray(tensors[prefix + "self_attn.q_norm.weight"], jnp.float32)
        p["k_norm"] = jnp.asarray(tensors[prefix + "self_attn.k_norm.weight"], jnp.float32)
        x, hessians = layer_forward(p, x)
        for group, h in hessians.items():
            save(f"H:{layer}{group}", np.asarray(h, np.float32))
        del p, hessians
        gc.collect()
        print(f"layer {layer} {time.time() - start:.0f}s", flush=True)
    save("n", np.int64(batch * num_tokens))
print("wrote", out)
