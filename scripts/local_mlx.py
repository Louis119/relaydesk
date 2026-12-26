"""Optional, single-model loopback adapter for Apple Silicon. Run in a separate env."""

import hashlib
import json
import os
from argparse import ArgumentParser
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware


class Prompt(BaseModel):
    model: str
    messages: list[dict[str, str]] = Field(min_length=1, max_length=4)
    max_tokens: int = Field(default=12, ge=1, le=48)


def create(folder: Path):
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    from mlx_lm import generate, load

    with (folder / "model.safetensors").open("rb") as f:
        model_name = {
            "392e8d466d56100ada00eb82031fb854297fc9e389b7d303eba3af114e87bce2": "Qwen3-0.6B-4bit",
            "f5a0d9dd3efa73510542a8023d610ff26be2b4b020d181cfc4bedaa1fcc5dd9e": "Qwen3.5-0.8B-4bit",
        }.get(hashlib.file_digest(f, "sha256").hexdigest())
        if not model_name:
            raise ValueError("Expected one of the documented MLX Qwen weights.")
    manifest = json.loads(Path(__file__).with_name("mlx_models.json").read_text(encoding="utf-8"))
    parts = manifest["q35" if model_name.startswith("Qwen3.5-") else "qwen"]["files"]
    files = {part["name"]: part["sha256"] for part in parts}
    if len(files) != len(parts):
        raise ValueError("Duplicate filenames in the model manifest.")
    for filename, digest in files.items():
        if filename == "model.safetensors":
            continue
        with (folder / filename).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError("Unexpected model file " + filename)
    allowed = set(files) | {"README.md", ".gitattributes", "LICENSE", "LICENSE.txt"}
    if any(f.is_file() and f.name not in allowed for f in folder.iterdir()):
        raise ValueError(
            "Unexpected files in model directory. Use scripts.models in a clean directory."
        )
    model, tokenizer = load(str(folder), tokenizer_config={"trust_remote_code": False})
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "host.docker.internal"]
    )

    @app.get("/health")
    async def health():
        return {"model": model_name, "runtime": "mlx"}

    @app.post("/v1/chat/completions")
    async def chat(request: Request, body: Prompt):
        if body.model != model_name:
            raise HTTPException(422)
        if request.headers.get("origin") or any(
            m.get("role") not in ("system", "user") for m in body.messages
        ):
            raise HTTPException(403)
        if sum(len(m.get("content", "")) for m in body.messages) > 4000:
            raise HTTPException(413)
        prompt = tokenizer.apply_chat_template(
            body.messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
        )
        text = generate(model, tokenizer, prompt=prompt, max_tokens=body.max_tokens, verbose=False)
        return {"choices": [{"message": {"role": "assistant", "content": text}}]}

    return app


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--port", type=int, default=19704)
    args = parser.parse_args()
    uvicorn.run(create(args.folder), host="127.0.0.1", port=args.port, access_log=False)
