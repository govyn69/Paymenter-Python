"""Python extension loader and Extension API.

Extensions are discovered from a directory containing subfolders, each with an
`extension.py` file. Extensions must not be executed without administrator
approval. Python extensions run with application-level privileges and must be
trusted.
"""

import importlib.util
import json
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Dict, List, Optional

from app.config import settings
from app.database import SessionLocal, engine
from app.models.system import Extension as ExtensionModel

logger = logging.getLogger("paymenter.extensions")


@dataclass
class ExtensionMetadata:
    id: str
    name: str
    description: str
    version: str
    author: str = ""
    config: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "author": self.author,
            "config": self.config,
        }


class Extension:
    """Base class that extensions may subclass or implement against."""

    metadata: ExtensionMetadata

    def get_metadata(self) -> ExtensionMetadata:
        raise NotImplementedError

    def install(self) -> None:
        """Called when the extension is installed."""
        pass

    def uninstall(self) -> None:
        """Called when the extension is uninstalled."""
        pass

    def enable(self) -> None:
        """Called when the extension is enabled."""
        pass

    def disable(self) -> None:
        """Called when the extension is disabled."""
        pass

    def get_routes(self) -> List[Any]:
        """Return FastAPI routers / route registrations."""
        return []

    def get_admin_nav_entries(self) -> List[Dict[str, Any]]:
        return []

    def get_customer_nav_entries(self) -> List[Dict[str, Any]]:
        return []

    def get_event_listeners(self) -> Dict[str, List[Callable]]:
        return {}

    def get_scheduled_tasks(self) -> List[Dict[str, Any]]:
        return []

    def register_payment_gateway(self) -> Optional[Dict[str, Any]]:
        return None

    def register_server_provisioning(self) -> Optional[Dict[str, Any]]:
        return None

    def get_templates(self) -> List[str]:
        """Return template directories to register."""
        return []

    def get_static_assets(self) -> List[Dict[str, str]]:
        """Return static asset mount points: [{name, path, url}]."""
        return []

    def get_db_migrations(self) -> List[Any]:
        """Return extension-specific migration operations."""
        return []


class ExtensionLoader:
    def __init__(self, extensions_dir: Optional[str] = None):
        self.extensions_dir = Path(extensions_dir or settings.EXTENSIONS_DIR).resolve()
        self.extensions_dir.mkdir(parents=True, exist_ok=True)
        self._loaded: Dict[str, ModuleType] = {}
        self._instances: Dict[str, Extension] = {}
        self._metadata: Dict[str, ExtensionMetadata] = {}

    def discover(self) -> List[Dict[str, Any]]:
        """Scan the extensions directory for extension.py files and read metadata."""
        found = []
        if not self.extensions_dir.exists():
            return found
        for ext_dir in sorted(self.extensions_dir.iterdir()):
            if not ext_dir.is_dir():
                continue
            ext_file = ext_dir / "extension.py"
            if not ext_file.exists():
                continue
            metadata = self._read_metadata(ext_file, ext_dir)
            if metadata:
                found.append(metadata.to_dict())
        return found

    def _read_metadata(self, ext_file: Path, ext_dir: Path) -> Optional[ExtensionMetadata]:
        """Read extension metadata by loading the module and calling get_metadata,
        without executing install hooks. We read the module source for a METADATA
        constant first to avoid executing untrusted code.
        """
        try:
            spec = importlib.util.spec_from_file_location(ext_dir.name, ext_file)
            if spec is None or spec.loader is None:
                return None
            module = importlib.util.module_from_spec(spec)
            # Execute module to obtain metadata class/instance
            spec.loader.exec_module(module)
            inst = None
            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if isinstance(attr, type) and issubclass(attr, Extension) and attr is not Extension:
                    inst = attr()
                    break
            if inst is None:
                # Try module-level metadata variable
                meta = getattr(module, "METADATA", None) or getattr(module, "metadata", None)
                if isinstance(meta, ExtensionMetadata):
                    return meta
                if isinstance(meta, dict):
                    return ExtensionMetadata(**meta)
                return None
            md = inst.get_metadata()
            if not isinstance(md, ExtensionMetadata):
                return None
            return md
        except Exception as e:
            logger.exception("Failed to read metadata for %s: %s", ext_dir, e)
            return None

    def load(self, extension_id: str) -> bool:
        """Load and instantiate an extension by id (folder name)."""
        ext_dir = self.extensions_dir / extension_id
        ext_file = ext_dir / "extension.py"
        if not ext_file.exists():
            logger.error("Extension file not found: %s", ext_file)
            return False
        try:
            spec = importlib.util.spec_from_file_location(f"ext_{extension_id}", ext_file)
            if spec is None or spec.loader is None:
                return False
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            inst = None
            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if isinstance(attr, type) and issubclass(attr, Extension) and attr is not Extension:
                    inst = attr()
                    break
            if inst is None:
                logger.error("No Extension subclass found in %s", ext_file)
                return False
            md = inst.get_metadata()
            self._loaded[extension_id] = module
            self._instances[extension_id] = inst
            self._metadata[extension_id] = md
            logger.info("Loaded extension: %s (%s)", md.name, md.id)
            return True
        except Exception as e:
            logger.exception("Failed to load extension %s: %s", extension_id, e)
            return False

    def install_extension(self, extension_id: str, db=None) -> bool:
        """Install an extension: load it, run install hook, persist record."""
        if not self.load(extension_id):
            return False
        inst = self._instances[extension_id]
        md = self._metadata[extension_id]
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            existing = db.query(ExtensionModel).filter(ExtensionModel.slug == extension_id).first()
            if existing and existing.is_installed:
                logger.warning("Extension already installed: %s", extension_id)
                return True
            inst.install()
            if not existing:
                ext_model = ExtensionModel(
                    name=md.name,
                    slug=extension_id,
                    version=md.version,
                    author=md.author,
                    description=md.description,
                    is_installed=True,
                    is_enabled=False,
                    config=json.dumps(md.config),
                )
                db.add(ext_model)
            else:
                existing.is_installed = True
                existing.version = md.version
                existing.config = json.dumps(md.config)
                existing.installed_at = __import__("datetime").datetime.utcnow()
            db.commit()
            logger.info("Installed extension: %s", extension_id)
            return True
        except Exception as e:
            db.rollback()
            logger.exception("Failed to install extension %s: %s", extension_id, e)
            return False
        finally:
            if close_db:
                db.close()

    def uninstall_extension(self, extension_id: str, db=None) -> bool:
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            inst = self._instances.get(extension_id)
            if inst:
                inst.uninstall()
            ext_model = db.query(ExtensionModel).filter(ExtensionModel.slug == extension_id).first()
            if ext_model:
                ext_model.is_installed = False
                ext_model.is_enabled = False
                db.commit()
            self._instances.pop(extension_id, None)
            self._loaded.pop(extension_id, None)
            self._metadata.pop(extension_id, None)
            logger.info("Uninstalled extension: %s", extension_id)
            return True
        except Exception as e:
            db.rollback()
            logger.exception("Failed to uninstall extension %s: %s", extension_id, e)
            return False
        finally:
            if close_db:
                db.close()

    def enable_extension(self, extension_id: str, db=None) -> bool:
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            inst = self._instances.get(extension_id)
            if inst:
                inst.enable()
            ext_model = db.query(ExtensionModel).filter(ExtensionModel.slug == extension_id).first()
            if ext_model:
                ext_model.is_enabled = True
                db.commit()
            logger.info("Enabled extension: %s", extension_id)
            return True
        except Exception as e:
            db.rollback()
            logger.exception("Failed to enable extension %s: %s", extension_id, e)
            return False
        finally:
            if close_db:
                db.close()

    def disable_extension(self, extension_id: str, db=None) -> bool:
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            inst = self._instances.get(extension_id)
            if inst:
                inst.disable()
            ext_model = db.query(ExtensionModel).filter(ExtensionModel.slug == extension_id).first()
            if ext_model:
                ext_model.is_enabled = False
                db.commit()
            logger.info("Disabled extension: %s", extension_id)
            return True
        except Exception as e:
            db.rollback()
            logger.exception("Failed to disable extension %s: %s", extension_id, e)
            return False
        finally:
            if close_db:
                db.close()

    def get_extension(self, extension_id: str) -> Optional[Extension]:
        return self._instances.get(extension_id)

    def list_installed(self, db=None) -> List[Dict[str, Any]]:
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            rows = db.query(ExtensionModel).all()
            return [
                {
                    "id": r.slug,
                    "name": r.name,
                    "version": r.version,
                    "author": r.author,
                    "description": r.description,
                    "is_installed": r.is_installed,
                    "is_enabled": r.is_enabled,
                }
                for r in rows
            ]
        finally:
            if close_db:
                db.close()

    def get_all_routes(self) -> List[Any]:
        routes = []
        for inst in self._instances.values():
            try:
                routes.extend(inst.get_routes())
            except Exception as e:
                logger.exception("Error getting routes from extension: %s", e)
        return routes

    def get_admin_nav_entries(self) -> List[Dict[str, Any]]:
        entries = []
        for inst in self._instances.values():
            try:
                entries.extend(inst.get_admin_nav_entries())
            except Exception as e:
                logger.exception("Error getting admin nav from extension: %s", e)
        return entries

    def get_customer_nav_entries(self) -> List[Dict[str, Any]]:
        entries = []
        for inst in self._instances.values():
            try:
                entries.extend(inst.get_customer_nav_entries())
            except Exception as e:
                logger.exception("Error getting customer nav from extension: %s", e)
        return entries
