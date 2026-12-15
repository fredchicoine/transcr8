"""Modèle de langue local (MLX) pour le résumé et la traduction. Rien ne quitte le Mac.

Le modèle est un Qwen2.5 Instruct quantifié en 4 bits (licence Apache 2.0, usage commercial
permis) : 7B si le Mac a 16 Go de mémoire ou plus, 1.5B sinon. On l'utilise APRÈS la session,
jamais pendant l'enregistrement, pour ne pas ralentir la transcription en direct.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Protocol

from transcr8.config import models_dir

log = logging.getLogger(__name__)

LLM_MODELS = {   # dossier local → dépôt Hugging Face (téléchargé par packaging/download_models.py)
    "qwen2.5-7b-instruct-4bit": "mlx-community/Qwen2.5-7B-Instruct-4bit",
    "qwen2.5-1.5b-instruct-4bit": "mlx-community/Qwen2.5-1.5B-Instruct-4bit",
}


class Backend(Protocol):
    def chat(self, system: str, user: str, max_tokens: int = 1024) -> str: ...


def model_path() -> Path | None:
    for name in LLM_MODELS:
        p = models_dir() / name
        if (p / "config.json").is_file() and any(p.glob("*.safetensors")):   # téléchargement complet
            return p
    return None


def available() -> bool:
    try:
        import mlx_lm  # noqa: F401
    except Exception:
        return False
    return model_path() is not None


class MLXBackend:
    _cache: tuple | None = None

    def __init__(self):
        path = model_path()
        if path is None:
            raise RuntimeError("Le modèle de résumé n'est pas installé. Relancez « Installer Transcr8 ».")
        if MLXBackend._cache is None or MLXBackend._cache[0] != path:
            from mlx_lm import load
            log.info("Chargement du modèle de langue %s", path.name)
            model, tok = load(str(path))
            MLXBackend._cache = (path, model, tok)
        _, self.model, self.tok = MLXBackend._cache

    def chat(self, system: str, user: str, max_tokens: int = 1024) -> str:
        from mlx_lm import generate
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        prompt = self.tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False)
        try:
            from mlx_lm.sample_utils import make_sampler
            out = generate(self.model, self.tok, prompt=prompt, max_tokens=max_tokens,
                           sampler=make_sampler(temp=0.2), verbose=False)
        except ImportError:   # anciennes versions de mlx-lm
            out = generate(self.model, self.tok, prompt=prompt, max_tokens=max_tokens, verbose=False)
        return out.strip()


_factory: Callable[[], Backend] = MLXBackend


def get_backend() -> Backend:
    return _factory()


def set_backend_factory(f: Callable[[], Backend]) -> None:
    """Pour les tests : remplace le modèle par un faux."""
    global _factory
    _factory = f
