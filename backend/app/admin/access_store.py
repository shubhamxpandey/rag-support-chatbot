from typing import Literal

Permission = Literal["stats.read", "models.read", "models.write", "credentials.manage"]
PERMISSION_CATALOG = {
    "stats.read": {"group": "Analytics", "label": "View platform statistics"},
    "models.read": {"group": "AI models", "label": "View model settings"},
    "models.write": {"group": "AI models", "label": "Change primary and fallback models"},
    "credentials.manage": {"group": "AI providers", "label": "Manage provider keys"},
}


class AccessStore:
    def __init__(self, database):
        self.database = database

    def admin_permissions(self):
        with self.database.connection() as connection:
            return [row["permission"] for row in connection.execute(
                "SELECT permission FROM admin_permissions ORDER BY permission"
            )]

    def effective(self, role):
        if role == "super_admin":
            return list(PERMISSION_CATALOG)
        return self.admin_permissions() if role == "admin" else []

    def replace_admin_permissions(self, permissions):
        with self.database.connection() as connection:
            connection.execute("SELECT id FROM admin_permission_policy WHERE id = 1 FOR UPDATE")
            connection.execute("DELETE FROM admin_permissions")
            connection.cursor().executemany(
                "INSERT INTO admin_permissions (permission) VALUES (%s)", [(item,) for item in permissions]
            )
