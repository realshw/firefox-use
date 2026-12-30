"""Read a Hugging Face model's config.json to check its architecture and whether it routes experts."""

exec(open("snippets/huggingface/gguf.py").read())

# Mixtral uses num_local_experts, Qwen MoE num_experts, DeepSeek n_routed_experts; some configs only carry
# moe_intermediate_size. Dense configs (Llama, SeedOss, Qwen2) have none of these fields.
HUGGINGFACE_MOE_KEYS = ('num_experts', 'num_local_experts', 'n_routed_experts', 'num_experts_per_tok',
                        'moe_intermediate_size')


def hf_config(driver, repo, revision='main', hub='huggingface', timeout=60):
    """GET <repo>'s config.json at revision from a tab on the hub; return the parsed dict.

    Raises RuntimeError on a non-200 or a fetch that never ran.
    """
    # The model card rarely says dense or MoE; config.json is the authoritative source. /raw/ serves the
    # file directly while /resolve/ redirects, which breaks a same-origin fetch's CORS mode.
    return hf_api_get(driver, '/%s/raw/%s/config.json' % (repo, revision), hub=hub, timeout=timeout)


def hf_is_moe(config):
    """True when a model config has expert routing fields; False for a dense model."""
    return any(config.get(key) for key in HUGGINGFACE_MOE_KEYS)
