"""Multi-project manager under data/projects/<slug>/ with safe zip export/import and legacy migration."""
import io
import json
import os
import re
import shutil
import threading
import zipfile
from pathlib import Path

from .store import Store

_LOCK = threading.Lock()
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
ALLOWED_ZIP_PREFIXES = ("glyphs/", "uploads/", "build/")
MAX_ZIP_FILES = 600
MAX_ZIP_UNCOMPRESSED = 80 * 1024 * 1024


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return (s[:48] or "project").strip("-") or "project"


class ProjectManager:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.projects_dir = self.root / "projects"
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self._active_file = self.root / "active.json"
        self._migrate_legacy()
        if not self._slugs():
            Store(self.projects_dir / "default")
            self._set_active("default")

    def _migrate_legacy(self) -> None:
        """Move legacy single-project files at data/ root into data/projects/default/."""
        legacy_items = [
            self.root / name for name in ("uploads", "glyphs", "build", "project.json")
            if (self.root / name).exists()
        ]
        has_files = any(
            (p.is_file() or (p.is_dir() and any(p.iterdir())))
            for p in legacy_items
        )
        if not has_files:
            return
        target = self.projects_dir / self._get_active_raw()
        target.mkdir(parents=True, exist_ok=True)
        for item in legacy_items:
            dst = target / item.name
            if item.is_file():
                if not dst.exists():
                    shutil.move(str(item), str(dst))
                else:
                    item.unlink()
            elif item.is_dir():
                dst.mkdir(parents=True, exist_ok=True)
                for child in list(item.iterdir()):
                    dest_child = dst / child.name
                    if dest_child.exists():
                        dest_child.unlink()
                    shutil.move(str(child), str(dest_child))
                try:
                    item.rmdir()
                except OSError:
                    pass

    def _slugs(self) -> list[str]:
        return sorted(
            p.name for p in self.projects_dir.iterdir()
            if p.is_dir() and SLUG_RE.match(p.name)
        )

    def _get_active_raw(self) -> str:
        with _LOCK:
            if self._active_file.exists():
                try:
                    slug = json.loads(self._active_file.read_text("utf-8")).get("active", "default")
                    if SLUG_RE.match(str(slug)):
                        return str(slug)
                except (json.JSONDecodeError, OSError):
                    pass
        return "default"

    def _set_active(self, slug: str) -> None:
        with _LOCK:
            tmp = self._active_file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"active": slug}), "utf-8")
            os.replace(tmp, self._active_file)

    @property
    def active_slug(self) -> str:
        slug = self._get_active_raw()
        if (self.projects_dir / slug).is_dir():
            return slug
        slugs = self._slugs()
        chosen = slugs[0] if slugs else "default"
        Store(self.projects_dir / chosen)
        self._set_active(chosen)
        return chosen

    def store(self, slug: str | None = None) -> Store:
        self._migrate_legacy()
        if slug is None:
            return Store(self.projects_dir / self.active_slug)
        if not SLUG_RE.match(slug) or not (self.projects_dir / slug).is_dir():
            raise KeyError(f"Project '{slug}' not found.")
        return Store(self.projects_dir / slug)

    def _summary(self, slug: str) -> dict:
        st = Store(self.projects_dir / slug)
        settings = st.settings
        glyph_files = list((st.root / "glyphs").glob("*.png"))
        chars = len({p.stem.split("_")[0] for p in glyph_files})
        mtimes = [st.root.stat().st_mtime]
        proj_json = st.root / "project.json"
        if proj_json.exists():
            mtimes.append(proj_json.stat().st_mtime)
        if st.font_path.exists():
            mtimes.append(st.font_path.stat().st_mtime)
        return {
            "slug": slug,
            "name": settings["family"],
            "chars": chars,
            "has_font": st.font_path.exists(),
            "has_woff2": st.woff2_path.exists(),
            "updated_at": round(max(mtimes), 3),
            "active": slug == self.active_slug,
        }

    def list_projects(self) -> list[dict]:
        self._migrate_legacy()
        items = [self._summary(s) for s in self._slugs()]
        items.sort(key=lambda x: x["updated_at"], reverse=True)
        return items

    def _unique_slug(self, base: str) -> str:
        slug = slugify(base)
        if not (self.projects_dir / slug).exists():
            return slug
        i = 2
        while (self.projects_dir / f"{slug[:42]}-{i}").exists():
            i += 1
        return f"{slug[:42]}-{i}"

    def create(self, name: str) -> dict:
        clean = (name or "").strip()[:60] or "Untitled Font"
        slug = self._unique_slug(clean)
        st = Store(self.projects_dir / slug)
        st.save_settings({"family": clean})
        self._set_active(slug)
        return self._summary(slug)

    def rename(self, slug: str, name: str) -> dict:
        st = self.store(slug)
        clean = (name or "").strip()[:60]
        if not clean:
            raise ValueError("Project name cannot be empty.")
        st.save_settings({"family": clean})
        return self._summary(slug)

    def duplicate(self, slug: str, name: str | None = None) -> dict:
        src = self.store(slug)
        new_name = (name or "").strip()[:60] or f"{src.settings['family'][:52]} Copy"
        new_slug = self._unique_slug(new_name)
        shutil.copytree(src.root, self.projects_dir / new_slug)
        st = Store(self.projects_dir / new_slug)
        st.save_settings({"family": new_name})
        self._set_active(new_slug)
        return self._summary(new_slug)

    def delete(self, slug: str) -> None:
        st = self.store(slug)
        shutil.rmtree(st.root)
        remaining = self._slugs()
        if not remaining:
            Store(self.projects_dir / "default")
            self._set_active("default")
        elif slug == self._get_active_raw():
            self._set_active(remaining[0])

    def select(self, slug: str) -> dict:
        self.store(slug)
        self._set_active(slug)
        return self._summary(slug)

    def export_zip(self, slug: str) -> tuple[str, bytes]:
        st = self.store(slug)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            proj = st.root / "project.json"
            if proj.exists():
                zf.write(proj, "project.json")
            for sub in ("uploads", "glyphs", "build"):
                folder = st.root / sub
                if folder.exists():
                    for f in sorted(folder.iterdir()):
                        if f.is_file():
                            zf.write(f, f"{sub}/{f.name}")
        return f"{slug}.openfont.zip", buf.getvalue()

    def import_zip(self, data: bytes, name: str | None = None) -> dict:
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as e:
            raise ValueError("That file is not a valid .zip archive.") from e

        with zf:
            infos = [i for i in zf.infolist() if not i.is_dir()]
            if len(infos) > MAX_ZIP_FILES:
                raise ValueError("Archive contains too many files.")
            if sum(i.file_size for i in infos) > MAX_ZIP_UNCOMPRESSED:
                raise ValueError("Archive exceeds maximum uncompressed size (80 MB).")

            valid_entries = []
            proj_meta = {}
            for info in infos:
                norm = info.filename.replace("\\", "/").lstrip("/")
                if ".." in norm.split("/") or norm.startswith("/"):
                    raise ValueError("Archive contains unsafe paths.")
                if norm == "project.json":
                    proj_meta = json.loads(zf.read(info).decode("utf-8"))
                    valid_entries.append((info, norm))
                elif norm.startswith(ALLOWED_ZIP_PREFIXES) and norm.count("/") == 1:
                    valid_entries.append((info, norm))

            if not valid_entries:
                raise ValueError("Archive does not look like an OpenFont project.")

            family = (name or "").strip()[:60] or str(proj_meta.get("family", "")).strip()[:60] or "Imported Font"
            slug = self._unique_slug(family)
            st = Store(self.projects_dir / slug)
            for info, norm in valid_entries:
                dest = st.root / norm
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(zf.read(info))
            st.save_settings({"family": family})
            self._set_active(slug)
            return self._summary(slug)
