"""FontDiffuser adapter for Google Colab Pro (A100/L4/T4) with Japanese Shinjitai fine-tuning."""

from __future__ import annotations

import json
import random
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image, ImageOps

from .charset import StyleReferenceMatcher, load_joyo_kanji
from .content_render import render_content_glyph


FONTDIFFUSER_REPO = "https://github.com/yeungchenwa/FontDiffuser.git"
HF_SPACE_REPO = "yeungchenwa/FontDiffuser-Gradio"


@dataclass
class GPUProfile:
    device: str
    gpu_name: str
    vram_gb: float
    batch_size: int
    ft_batch_size: int
    dtype: str  # "bf16" | "fp16" | "fp32"


def detect_gpu_profile() -> GPUProfile:
    """Auto-tune batch sizes and precision for Colab Pro GPUs (A100 / L4 / T4 / CPU)."""
    try:
        import torch

        if torch.cuda.is_available():
            name = torch.cuda.get_device_name(0)
            vram = torch.cuda.get_device_properties(0).total_memory / (1024**3)
            if vram >= 35:  # A100 40GB/80GB
                return GPUProfile("cuda", name, round(vram, 1), batch_size=32, ft_batch_size=8, dtype="bf16")
            if vram >= 20:  # L4 24GB / A10G
                return GPUProfile("cuda", name, round(vram, 1), batch_size=24, ft_batch_size=6, dtype="bf16")
            return GPUProfile("cuda", name, round(vram, 1), batch_size=12, ft_batch_size=4, dtype="fp16")
    except Exception:
        pass
    return GPUProfile("cpu", "CPU", 0.0, batch_size=2, ft_batch_size=2, dtype="fp32")


def ensure_fontdiffuser_repo_and_ckpt(work_dir: Path) -> tuple[Path, Path]:
    """Clone FontDiffuser and download pretrained weights from Hugging Face Space."""
    repo_dir = work_dir / "FontDiffuser"
    ckpt_dir = work_dir / "ckpt"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    if not repo_dir.exists():
        subprocess.run(
            ["git", "clone", "--depth", "1", FONTDIFFUSER_REPO, str(repo_dir)],
            check=True,
        )

    needed = ["unet.pth", "content_encoder.pth", "style_encoder.pth"]
    if not all((ckpt_dir / f).exists() for f in needed):
        from huggingface_hub import hf_hub_download

        for fname in needed:
            target = ckpt_dir / fname
            if not target.exists():
                downloaded = hf_hub_download(
                    repo_id=HF_SPACE_REPO,
                    repo_type="space",
                    filename=f"ckpt/{fname}",
                    local_dir=str(work_dir),
                )
                Path(downloaded).replace(target) if Path(downloaded) != target else None

    return repo_dir, ckpt_dir


def _load_fontdiffuser_models(repo_dir: Path, ckpt_dir: Path, device: str):
    """Load FontDiffuser UNet, ContentEncoder, StyleEncoder, and DPM-Solver++ pipeline."""
    import torch

    if str(repo_dir) not in sys.path:
        sys.path.insert(0, str(repo_dir))

    from configs.fontdiffuser import get_parser
    from src import (
        ContentEncoder,
        FontDiffuserDPMPipeline,
        FontDiffuserModelDPM,
        StyleEncoder,
        UNet,
    )
    from src.dpm_solver.pipeline_dpm_solver import FontDiffuserDPMPipeline as _  # noqa: F401
    from diffusers import DDPMScheduler

    parser = get_parser()
    args = parser.parse_args([])
    args.resolution = 96
    args.content_image_size = 96
    args.style_image_size = 96
    args.ckpt_dir = str(ckpt_dir)
    args.device = device

    unet = UNet(
        sample_size=args.resolution,
        in_channels=3,
        out_channels=3,
        flip_sin_to_cos=True,
        freq_shift=0,
        down_block_types=(
            "DownBlock2D",
            "MCADownBlock2D",
            "MCADownBlock2D",
            "DownBlock2D",
        ),
        up_block_types=(
            "UpBlock2D",
            "StyleRSIUpBlock2D",
            "StyleRSIUpBlock2D",
            "UpBlock2D",
        ),
        block_out_channels=(64, 128, 256, 512),
        layers_per_block=2,
        downsample_padding=1,
        mid_block_scale_factor=1,
        act_fn="silu",
        norm_num_groups=32,
        norm_eps=1e-5,
        cross_attention_dim=(64 * 16, 128 * 8, 256 * 4, 512 * 2),
        attention_head_dim=1,
        channel_attn=True,
        content_encoder_downsample_size=3,
        content_start_channel=64,
        reduction=32,
    )
    style_encoder = StyleEncoder(
        G_ch=64,
        resolution=args.style_image_size,
    )
    content_encoder = ContentEncoder(
        G_ch=64,
        resolution=args.content_image_size,
    )

    unet.load_state_dict(torch.load(ckpt_dir / "unet.pth", map_location="cpu"))
    style_encoder.load_state_dict(torch.load(ckpt_dir / "style_encoder.pth", map_location="cpu"))
    content_encoder.load_state_dict(torch.load(ckpt_dir / "content_encoder.pth", map_location="cpu"))

    unet.to(device)
    style_encoder.to(device)
    content_encoder.to(device)

    noise_scheduler = DDPMScheduler(
        num_train_timesteps=1000,
        beta_start=0.0001,
        beta_end=0.02,
        beta_schedule="scaled_linear",
        trained_betas=None,
        variance_type="fixed_small",
        clip_sample=True,
    )
    model = FontDiffuserModelDPM(
        unet=unet,
        style_encoder=style_encoder,
        content_encoder=content_encoder,
    )
    pipe = FontDiffuserDPMPipeline(
        model=model,
        ddpm_train_scheduler=noise_scheduler,
        model_type="noise",
        guidance_type="classifier-free",
        guidance_scale=7.5,
    )
    return model, pipe, noise_scheduler


def _pil_to_tensor(img: Image.Image, size: int = 96):
    import torch
    from torchvision import transforms

    tf = transforms.Compose(
        [
            transforms.Resize((size, size), interpolation=transforms.InterpolationMode.BILINEAR),
            transforms.ToTensor(),
            transforms.Normalize([0.5, 0.5, 0.5], [0.5, 0.5, 0.5]),
        ]
    )
    return tf(img.convert("RGB"))


def _tensor_to_pil(tensor) -> Image.Image:
    t = (tensor.clamp(-1, 1) + 1.0) / 2.0
    arr = (t.permute(1, 2, 0).detach().cpu().numpy() * 255).clip(0, 255).astype("uint8")
    return Image.fromarray(arr)


def finetune_on_user_handwriting(
    model,
    noise_scheduler,
    user_pngs: dict[str, Path],
    ref_font_path: Path,
    device: str,
    steps: int = 600,
    lr: float = 1.5e-5,
    batch_size: int = 4,
    save_dir: Path | None = None,
    progress_cb: Callable[[int, int, float], None] | None = None,
) -> None:
    """Lightweight personal fine-tuning pairing Noto Sans JP content with user handwriting.

    This anchors the model firmly to Japanese Shinjitai skeletons while adapting
    stroke endings, slant, and proportions to the user's personal handwriting.
    """
    import torch
    import torch.nn.functional as F

    chars = list(user_pngs.keys())
    if len(chars) < 5:
        raise ValueError("At least 5 handwritten sample glyphs are required for fine-tuning.")

    # Pre-render Noto Sans JP content tensors and load user handwriting tensors
    content_tensors = {
        c: _pil_to_tensor(render_content_glyph(c, ref_font_path, size=96), size=96)
        for c in chars
    }
    target_tensors = {
        c: _pil_to_tensor(Image.open(user_pngs[c]).convert("RGB"), size=96)
        for c in chars
    }

    model.train()
    # Freeze content_encoder so Japanese Shinjitai structural understanding stays intact
    for p in model.content_encoder.parameters():
        p.requires_grad = False

    trainable = list(model.unet.parameters()) + list(model.style_encoder.parameters())
    optimizer = torch.optim.AdamW(trainable, lr=lr, weight_decay=1e-2)

    for step in range(1, steps + 1):
        batch_chars = random.choices(chars, k=batch_size)
        style_chars = [random.choice(chars) for _ in range(batch_size)]

        x0 = torch.stack([target_tensors[c] for c in batch_chars]).to(device)
        xc = torch.stack([content_tensors[c] for c in batch_chars]).to(device)
        xs = torch.stack([target_tensors[c] for c in style_chars]).to(device)

        # Classifier-free guidance dropout (10%)
        if random.random() < 0.10:
            xs = torch.ones_like(xs)

        noise = torch.randn_like(x0)
        timesteps = torch.randint(
            0, noise_scheduler.config.num_train_timesteps, (batch_size,), device=device
        ).long()
        noisy = noise_scheduler.add_noise(x0, noise, timesteps)

        pred_noise = model(
            x_t=noisy,
            timesteps=timesteps,
            style_images=xs,
            content_images=xc,
            content_encoder_downsample_size=3,
        )
        loss = F.mse_loss(pred_noise, noise)

        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(trainable, 1.0)
        optimizer.step()

        if progress_cb and (step % 50 == 0 or step == steps):
            progress_cb(step, steps, float(loss.item()))

    model.eval()
    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)
        torch.save(model.unet.state_dict(), save_dir / "unet.pth")
        torch.save(model.style_encoder.state_dict(), save_dir / "style_encoder.pth")
        torch.save(model.content_encoder.state_dict(), save_dir / "content_encoder.pth")


def generate_missing_kanji_batch(
    work_dir: Path,
    user_pngs: dict[str, Path],
    ref_font_path: Path,
    output_png_dir: Path,
    mode: str = "finetune",  # "finetune" | "zero_shot"
    ft_steps: int = 600,
    num_inference_steps: int = 20,
    guidance_scale: float = 7.5,
    target_chars: list[str] | None = None,
    seed: int = 42,
    flush_every: int = 100,
) -> dict[str, Path]:
    """End-to-end resumable AI generation of all missing Joyo Kanji."""
    import torch

    profile = detect_gpu_profile()
    print(f"[TegakiAI] Device: {profile.gpu_name} ({profile.vram_gb} GB VRAM), mode={mode}")

    repo_dir, ckpt_dir = ensure_fontdiffuser_repo_and_ckpt(work_dir)
    ft_ckpt_dir = work_dir / "ckpt_finetuned"
    active_ckpt = ft_ckpt_dir if (mode == "finetune" and (ft_ckpt_dir / "unet.pth").exists()) else ckpt_dir
    model, pipe, noise_scheduler = _load_fontdiffuser_models(repo_dir, active_ckpt, profile.device)

    if mode == "finetune" and not (ft_ckpt_dir / "unet.pth").exists():
        print(f"[TegakiAI] Running Japanese Shinjitai personal fine-tuning ({ft_steps} steps)...")
        finetune_on_user_handwriting(
            model=model,
            noise_scheduler=noise_scheduler,
            user_pngs=user_pngs,
            ref_font_path=ref_font_path,
            device=profile.device,
            steps=ft_steps,
            batch_size=profile.ft_batch_size,
            save_dir=ft_ckpt_dir,
            progress_cb=lambda s, t, l: print(f"  FT step {s}/{t} | loss={l:.4f}"),
        )

    joyo_list = load_joyo_kanji()
    if target_chars is None:
        target_chars = [k.char for k in joyo_list if k.char not in user_pngs]

    matcher = StyleReferenceMatcher(joyo_list, user_pngs.keys())
    output_png_dir.mkdir(parents=True, exist_ok=True)
    progress_file = output_png_dir / "progress.json"

    generated: dict[str, Path] = {}
    todo: list[str] = []
    for ch in target_chars:
        out_path = output_png_dir / f"U+{ord(ch):04X}.png"
        if out_path.exists():
            generated[ch] = out_path
        else:
            todo.append(ch)

    print(f"[TegakiAI] Already generated: {len(generated)} | Remaining: {len(todo)}")
    if not todo:
        return generated

    # Cache user style tensors
    style_cache = {
        c: _pil_to_tensor(Image.open(p).convert("RGB"), size=96).to(profile.device)
        for c, p in user_pngs.items()
    }

    bs = profile.batch_size
    generator = torch.Generator(device=profile.device).manual_seed(seed)

    with torch.no_grad():
        for start in range(0, len(todo), bs):
            chunk = todo[start : start + bs]
            xc = torch.stack(
                [_pil_to_tensor(render_content_glyph(ch, ref_font_path, size=96), size=96) for ch in chunk]
            ).to(profile.device)
            # Pick the best matching handwritten reference kanji per target kanji
            xs = torch.stack(
                [style_cache[matcher.match(ch, top_k=1)[0]] for ch in chunk]
            ).to(profile.device)

            pipe.guidance_scale = guidance_scale
            images = pipe.generate(
                content_images=xc,
                style_images=xs,
                batch_size=len(chunk),
                order=2,
                num_inference_step=num_inference_steps,
                content_encoder_downsample_size=3,
                t_start=None,
                t_end=None,
                dm_size=(96, 96),
                algorithm_type="dpmsolver++",
                skip_type="time_uniform",
                method="multistep",
                correcting_x0_fn=None,
            )

            for idx, ch in enumerate(chunk):
                out_path = output_png_dir / f"U+{ord(ch):04X}.png"
                pil_img = images[idx] if isinstance(images[idx], Image.Image) else _tensor_to_pil(images[idx])
                pil_img.save(out_path, format="PNG")
                generated[ch] = out_path

            if (start + len(chunk)) % flush_every < bs or (start + len(chunk)) >= len(todo):
                progress_file.write_text(
                    json.dumps({"completed": len(generated), "total": len(target_chars)}, indent=2),
                    encoding="utf-8",
                )
                print(f"  Generated {len(generated)}/{len(target_chars)} kanji...")

    return generated
