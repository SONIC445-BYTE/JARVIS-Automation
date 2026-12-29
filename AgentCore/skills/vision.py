"""
Camera description and image generation (ported from Vision/ and
TextToImage/, v3.24).

Camera ("what do you see", "read this"): LOCAL ONLY. The photo is taken with
the PC's camera, described by a vision model running in the local Ollama
(e.g. `ollama pull llava` or `moondream`), and deleted afterwards. The old
code sent every photo to DeepInfra's website-embed endpoint with spoofed
browser headers; in a hospital the camera can see patients and records, so
photos must not leave the PC. Each capture writes an audit record.

Image generation ("generate an image of ..."): ONLINE and OFF by default.
The old code used api.airforce, an unofficial free proxy. Now it only runs
when an OpenAI-compatible images endpoint is configured:
  JARVIS_IMAGE_API_URL  e.g. https://api.openai.com/v1/images/generations
  JARVIS_IMAGE_API_KEY
  JARVIS_IMAGE_MODEL    optional
What leaves the PC: the prompt text only.
"""
from __future__ import annotations

import base64
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

from AgentCore import halt, stays_here

from .base import Skill, SkillResult, audit_skill

OLLAMA = os.environ.get("JARVIS_OLLAMA_URL", "http://localhost:11434")
# gemma3 left out: its 1b size is text-only. Set JARVIS_VISION_MODEL to use it.
_VISION_HINTS = ("llava", "vision", "moondream", "bakllava", "minicpm-v", "qwen2.5vl", "qwen2-vl", "llama4")


def is_loopback(url: str) -> bool:
    """Camera photos may only go to a model on this PC (review F6)."""
    from urllib.parse import urlparse
    import ipaddress
    host = (urlparse(url).hostname or "").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class LocalVision:
    def __init__(self, ollama: str = OLLAMA):
        self.ollama = ollama

    def pick_model(self) -> Optional[str]:
        if not is_loopback(self.ollama):
            raise PermissionError(f"JARVIS_OLLAMA_URL points off this PC ({self.ollama}); camera photos stay local")
        from AgentCore.local_http import local_get
        tags = local_get(f"{self.ollama}/api/tags", timeout=3).json().get("models", [])
        forced = os.environ.get("JARVIS_VISION_MODEL")
        from AgentCore.local_http import in_the_cloud  # Ollama's online models are no place for a camera photo
        names = [t.get("name", "") for t in tags
                 if not (in_the_cloud(t.get("name", "")) or t.get("remote_host") or t.get("remote_model"))]
        if forced:
            if forced in names or f"{forced}:latest" in names:
                return forced
            # The name as it is on this PC: a bare "llava" would mean "llava:latest", which may be an online one.
            return next((n for n in names if n.split(":")[0] == forced.split(":")[0]), None)
        for n in names:
            if any(h in n.lower() for h in _VISION_HINTS):
                return n
        return None

    def capture(self, path: Path, camera_index: int = 0) -> bool:
        import cv2
        cap = cv2.VideoCapture(camera_index)
        try:
            if not cap.isOpened():
                return False
            for _ in range(5):  # let auto-exposure settle
                ok, frame = cap.read()
            return bool(ok) and bool(cv2.imwrite(str(path), frame))
        finally:
            cap.release()

    def describe(self, model: str, image_path: Path, question: str) -> str:
        if not is_loopback(self.ollama):
            raise PermissionError("refusing to send a camera photo off this PC")
        img = base64.b64encode(image_path.read_bytes()).decode("ascii")
        from AgentCore.local_http import local_post
        r = local_post(f"{self.ollama}/api/generate", timeout=120, json={
            "model": model, "prompt": question, "images": [img], "stream": False,
            "options": {"temperature": 0.2}})
        r.raise_for_status()
        return (r.json().get("response") or "").strip()


def _image_dir() -> Path:
    return Path(os.environ.get("JARVIS_IMAGE_DIR") or Path.home() / "Pictures" / "JARVIS")


class ImageGenerator:
    def configured(self) -> bool:
        return bool(os.environ.get("JARVIS_IMAGE_API_URL") and os.environ.get("JARVIS_IMAGE_API_KEY"))

    def secure(self) -> bool:
        """The API key must not travel over plain http (review F6)."""
        url = os.environ.get("JARVIS_IMAGE_API_URL", "")
        return url.lower().startswith("https://") or is_loopback(url)

    def generate(self, prompt: str) -> Path:
        import requests
        prompt = stays_here.check(prompt, stays_here.SAID)
        body = {"prompt": prompt, "n": 1, "size": "1024x1024"}
        if os.environ.get("JARVIS_IMAGE_MODEL"):
            body["model"] = os.environ["JARVIS_IMAGE_MODEL"]
        # After a stop the service may still draw it, but nothing is kept and nothing opens.
        r = halt.unless_told(requests.post, os.environ["JARVIS_IMAGE_API_URL"], timeout=120, json=body,
                             headers={"Authorization": f"Bearer {os.environ['JARVIS_IMAGE_API_KEY']}"})
        r.raise_for_status()
        item = r.json()["data"][0]
        if item.get("b64_json"):
            data = base64.b64decode(item["b64_json"])
        else:
            data = halt.unless_told(requests.get, item["url"], timeout=60).content
        halt.check()
        out = _image_dir()
        out.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "-", prompt.lower()).strip("-")[:40] or "image"
        path = out / f"{time.strftime('%Y%m%d-%H%M%S')}-{slug}.png"
        path.write_bytes(data)
        return path

    def show(self, path: Path) -> None:
        halt.check()
        if hasattr(os, "startfile"):
            os.startfile(str(path))  # Windows: open in the default viewer


def make_skills(vision: Optional[LocalVision] = None, imagegen: Optional[ImageGenerator] = None) -> List[Skill]:
    vision = vision or LocalVision()
    imagegen = imagegen or ImageGenerator()

    def see(m, text):
        reading = bool(re.search(r"\bread\b", text, re.IGNORECASE))
        question = ("Read out exactly the text visible in this image. If there is none, say so."
                    if reading else "Describe what is in this image in two or three short sentences.")
        try:
            model = vision.pick_model()
        except PermissionError as e:
            return SkillResult(f"I won't do that: {e}.", ok=False)
        except Exception:
            return SkillResult("The camera description needs the local Ollama running, and it isn't.", ok=False)
        if not model:
            return SkillResult("No vision model is installed in Ollama. Run: ollama pull moondream, or llava.", ok=False)
        fd, tmp = tempfile.mkstemp(suffix=".png", prefix="jarvis_cam_")
        os.close(fd)
        path = Path(tmp)
        try:
            try:
                captured = vision.capture(path)
            except ImportError:
                return SkillResult("Camera support (opencv) isn't installed.", ok=False)
            warn = audit_skill("camera", "capture", "", text, captured, "" if captured else "camera not available")
            if not captured:
                return SkillResult("I couldn't take a picture. The camera may be in use, missing, or blocked in privacy settings.",
                                   ok=False, audit_warning=warn)
            try:
                answer = vision.describe(model, path, question)
            except Exception as e:
                return SkillResult(f"The vision model failed: {type(e).__name__}.", ok=False, audit_warning=warn)
            return SkillResult(answer or "The vision model gave no answer.", ok=bool(answer), audit_warning=warn)
        finally:
            try:
                path.unlink()
            except OSError:
                pass

    def gen(m, text):
        prompt = (m.group("prompt") or "").strip(" .")
        if not prompt:
            return SkillResult("What should the image show?", ok=False)
        if not imagegen.configured():
            return SkillResult("Image generation is off. It needs an online image service: set JARVIS_IMAGE_API_URL "
                               "and JARVIS_IMAGE_API_KEY.", ok=False)
        if not imagegen.secure():
            return SkillResult("JARVIS_IMAGE_API_URL must start with https, so the key isn't sent unencrypted.", ok=False)
        try:
            path = imagegen.generate(prompt)
        except stays_here.StaysHere as e:
            return SkillResult(str(e), ok=False)
        except Exception as e:
            warn = audit_skill("image_generation", "generate", prompt, text, False, type(e).__name__)
            return SkillResult(f"The image service failed: {type(e).__name__}.", ok=False, audit_warning=warn)
        warn = audit_skill("image_generation", "generate", prompt, text, True)
        try:
            imagegen.show(path)
        except Exception:
            pass
        return SkillResult(f"Done. I saved it as {path.name} in {path.parent}.", audit_warning=warn)

    return [
        Skill("camera_describe", [r"^(?:describe |tell me )?what (?:do you|can you|you) see\??$",
                                  r"^(?:describe|look at) (?:what(?:'s| is) )?(?:in front of (?:me|you|the camera)|this|the camera)$",
                                  r"^read (?:this|what(?:'s| is) (?:in front of (?:me|you)|on the camera))$",
                                  r"^(?:use|open|check) the camera and (?:tell me what you see|describe it|read it)$"], see),
        Skill("image_generation", [r"^(?:generate|create|make|draw) (?:an? |the )?(?:image|picture|photo|drawing) (?:of|showing) (?P<prompt>.+)$"],
              # no bare "draw X": in a hospital "draw blood" is not a picture request
              gen, changes_state=True),
    ]
