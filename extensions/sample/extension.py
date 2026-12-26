"""Sample extension demonstrating the Paymenter Python Extension API."""

from app.extensions.loader import Extension, ExtensionMetadata
from fastapi import APIRouter


class SampleExtension(Extension):
    metadata = ExtensionMetadata(
        id="sample",
        name="Sample Extension",
        description="A sample extension showing custom routes, nav entries, and events.",
        version="1.0.0",
        author="Paymenter Python",
    )

    def get_metadata(self) -> ExtensionMetadata:
        return self.metadata

    def install(self):
        print(f"[sample] Installing {self.metadata.name}")

    def uninstall(self):
        print(f"[sample] Uninstalling {self.metadata.name}")

    def enable(self):
        print(f"[sample] Enabling {self.metadata.name}")

    def disable(self):
        print(f"[sample] Disabling {self.metadata.name}")

    def get_admin_nav_entries(self):
        return [
            {
                "label": "Sample",
                "url": "/admin/extensions/sample",
                "icon": "🧩",
                "permission": "extensions.manage",
            }
        ]

    def get_customer_nav_entries(self):
        return []

    def get_routes(self):
        router = APIRouter(prefix="/admin/extensions/sample", tags=["sample"])

        @router.get("")
        def sample_page():
            return {"message": "Hello from the Sample Extension!"}

        return [router]

    def get_event_listeners(self):
        return {
            "invoice.paid": [lambda data: print(f"[sample] Invoice paid: {data}")]
        }

    def get_scheduled_tasks(self):
        return [
            {
                "id": "sample.daily",
                "name": "Daily Sample Task",
                "cron": "0 0 * * *",
                "handler": "sample_daily_task",
            }
        ]
