"""Public model artifact SHA256 inventory verified in CI 47032629226.

These are public file checksums, not credentials. Quality acceptance failed.
Offline lock is limited to this isolated pilot; not production approval.
"""
from copy import deepcopy

_LOCKED = {
    "added_tokens.json": {
        "size": 23,
        "sha256": "fb697283833d25e2c711f1bc37730ecd8b20f4bd5f015db1d84aefe0adc9155a"
    },
    "config.json": {
        "size": 1066,
        "sha256": "4e4430c95100d613df80fa01276f231931e1b535557cf62fbb3cc50323e50cca"
    },
    "model.safetensors": {
        "size": 557652046,
        "sha256": "65af59b1ff4450b09ecbf13ca35c840dbf038b26ff8e10e5ea89ca724828ed1e"
    },
    "special_tokens_map.json": {
        "size": 286,
        "sha256": "9463f61e1b109a8eb4688b829260d7c6b1e6dff04c98ff7269bb89e2b92369b9"
    },
    "spm.model": {
        "size": 4305025,
        "sha256": "13c8d666d62a7bc4ac8f040aab68e942c861f93303156cc28f5c7e885d86d6e3"
    },
    "tokenizer.json": {
        "size": 16331396,
        "sha256": "3aca3ce69a0a35aeb144a52c4f1d41c4246b8785f8f398315cc8fb6b24057810"
    },
    "tokenizer_config.json": {
        "size": 1256,
        "sha256": "df9fd3a4482cc4a866788244824573fab8e74dadd1609d4f0e5997f9e96921dc"
    }
}


def nli_manifest():
    return deepcopy(_LOCKED)


# Verified public artifact inventories: CI 47793166088 and 47847413668.
_MINILM = {
    "config.json": {
        "size": 1032,
        "sha256": "79862295be1538a947e0f56d495ef8d658c3eaebcfb42c7ad96229d195ca745d"
    },
    "model.safetensors": {
        "size": 427997022,
        "sha256": "91b323ccf247ec1e3b5925d566230bae7c52de8147e6062b42e250089a3fc80b"
    },
    "sentencepiece.bpe.model": {
        "size": 5069051,
        "sha256": "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865"
    },
    "special_tokens_map.json": {
        "size": 280,
        "sha256": "06e405a36dfe4b9604f484f6a1e619af1a7f7d09e34a8555eb0b77b66318067f"
    },
    "tokenizer.json": {
        "size": 17082758,
        "sha256": "098c131bb4423163db239755e309facaa6850059f850f9f3d88a78344a4b631c"
    },
    "tokenizer_config.json": {
        "size": 565,
        "sha256": "86139ce1f39e814bcdb99a6fe30c0c4983911508aad07417e616d994fb74eb25"
    }
}

_2MIL7 = {
    "added_tokens.json": {
        "size": 23,
        "sha256": "fb697283833d25e2c711f1bc37730ecd8b20f4bd5f015db1d84aefe0adc9155a"
    },
    "config.json": {
        "size": 1093,
        "sha256": "bc7b85f164a17c1b007d87fb99d3676f4a4d2e6511d2288dd3f5334dc0f34e6b"
    },
    "model.safetensors": {
        "size": 557652046,
        "sha256": "7c8e29f1115986d032e92b0fbaa0bdef1062a46f658b08705f237c05014a8541"
    },
    "special_tokens_map.json": {
        "size": 173,
        "sha256": "311de3f4eed9d76a43bf0d71f10e62e086ca65ccce9f15d5da0d2098bf519ecc"
    },
    "spm.model": {
        "size": 4305025,
        "sha256": "13c8d666d62a7bc4ac8f040aab68e942c861f93303156cc28f5c7e885d86d6e3"
    },
    "tokenizer.json": {
        "size": 16316151,
        "sha256": "e23095eb61ba944c7be3a5d3e8ec19e37ce7ced0daa03550bde03e83c21b3f8a"
    },
    "tokenizer_config.json": {
        "size": 467,
        "sha256": "25e9f84c6b43da7bff43a0aee8eeee2c8a39d246823d8464b9275ef704eab42f"
    }
}


def candidate_manifest(revision):
    if revision == "704310ca0bb8eb15bca150fc1e11083cd423dd02":
        return nli_manifest()
    if revision == "6ebbd640507e968c1e03eec6f56edd2a79388f36":
        return deepcopy(_MINILM)
    if revision == "08e97d4626c80790e50f75da74ed1fecfda644af":
        return deepcopy(_2MIL7)
    raise ValueError("Unsupported NLI candidate revision")
